from collections.abc import Iterable

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.realtime.events import RealtimeEvent
from app.modules.runs.models import SimulationPublicationRow


class OutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def enqueue(self, run_id: str, events: Iterable[RealtimeEvent]) -> None:
        self.session.add_all(
            SimulationPublicationRow(
                run_id=run_id,
                revision=event.payload.revision,
                event=event.model_dump(mode="json"),
            )
            for event in events
        )

    async def pending_runs(self) -> list[str]:
        return list(
            await self.session.scalars(
                select(SimulationPublicationRow.run_id).distinct()
            )
        )

    async def lock_run(self, run_id: str) -> bool:
        # This lock orders publication across processes without blocking recording.
        return bool(
            await self.session.scalar(
                select(
                    func.pg_try_advisory_xact_lock(
                        func.hashtextextended(f"simulation-publications:{run_id}", 0)
                    )
                )
            )
        )

    async def read_batch(
        self, run_id: str, limit: int
    ) -> list[tuple[int, dict[str, object]]]:
        rows = await self.session.execute(
            select(SimulationPublicationRow.id, SimulationPublicationRow.event)
            .where(SimulationPublicationRow.run_id == run_id)
            .order_by(SimulationPublicationRow.revision)
            .limit(limit)
        )
        return [(row_id, event) for row_id, event in rows]

    async def acknowledge(self, ids: list[int]) -> None:
        await self.session.execute(
            delete(SimulationPublicationRow).where(SimulationPublicationRow.id.in_(ids))
        )
