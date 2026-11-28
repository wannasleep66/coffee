import asyncio
import logging

from httpx import HTTPError
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import open_session
from app.modules.realtime.events import RealtimeEvent
from app.modules.realtime.transport import RealtimeTransport
from app.modules.runs.models import SimulationPublicationRow

_logger = logging.getLogger(__name__)
_event = TypeAdapter(RealtimeEvent)
_SEND_BATCH_SIZE = 64
_POLL_SECONDS = 1


class LiveOutboxPublisher:
    def __init__(
        self, factory: async_sessionmaker[AsyncSession], transport: RealtimeTransport
    ) -> None:
        self.factory = factory
        self.transport = transport
        self.ready = asyncio.Event()

    def wake(self) -> None:
        self.ready.set()

    async def run(self) -> None:
        while True:
            self.ready.clear()
            try:
                async with open_session(self.factory) as session:
                    run_ids = list(
                        await session.scalars(
                            select(SimulationPublicationRow.run_id).distinct()
                        )
                    )
                for run_id in run_ids:
                    if await self._publish_batch(run_id):
                        self.wake()
            except (OSError, SQLAlchemyError):
                _logger.debug("Live outbox is unavailable", exc_info=True)
            try:
                await asyncio.wait_for(self.ready.wait(), timeout=_POLL_SECONDS)
            except TimeoutError:
                continue

    async def _publish_batch(self, run_id: str) -> bool:
        async with open_session(self.factory) as session:
            # This lock orders publication across processes without blocking recording.
            locked = await session.scalar(
                select(
                    func.pg_try_advisory_xact_lock(
                        func.hashtextextended(f"simulation-publications:{run_id}", 0)
                    )
                )
            )
            if not locked:
                return False
            rows = await session.scalars(
                select(SimulationPublicationRow)
                .where(SimulationPublicationRow.run_id == run_id)
                .order_by(SimulationPublicationRow.revision)
                .limit(_SEND_BATCH_SIZE)
            )
            acknowledged: list[int] = []
            try:
                for row in rows:
                    event = _event.validate_python(row.event)
                    await self.transport.publish(f"public:run_{run_id}", event)
                    acknowledged.append(row.id)
            except HTTPError:
                _logger.debug(
                    "Retrying live publications for run %s", run_id, exc_info=True
                )
            if acknowledged:
                await session.execute(
                    delete(SimulationPublicationRow).where(
                        SimulationPublicationRow.id.in_(acknowledged)
                    )
                )
            return len(acknowledged) == _SEND_BATCH_SIZE
