import asyncio
import logging

from httpx import HTTPError
from pydantic import TypeAdapter
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import open_session
from app.modules.realtime.events import RealtimeEvent
from app.modules.realtime.transport import RealtimeTransport
from app.modules.runs.outbox_repository import OutboxRepository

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
                    run_ids = await OutboxRepository(session).pending_runs()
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
            repository = OutboxRepository(session)
            if not await repository.lock_run(run_id):
                return False
            rows = await repository.read_batch(run_id, _SEND_BATCH_SIZE)
            acknowledged: list[int] = []
            try:
                for row_id, payload in rows:
                    event = _event.validate_python(payload)
                    await self.transport.publish(f"public:run_{run_id}", event)
                    acknowledged.append(row_id)
            except HTTPError:
                _logger.debug(
                    "Retrying live publications for run %s", run_id, exc_info=True
                )
            if acknowledged:
                await repository.acknowledge(acknowledged)
            return len(acknowledged) == _SEND_BATCH_SIZE
