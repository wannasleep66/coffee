from datetime import datetime

from pydantic import TypeAdapter
from sqlalchemy import func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.runs.domain import ImportedRun, Recording
from app.modules.runs.filters import RunFilter
from app.modules.runs.models import ImportedRunRow

_recording = TypeAdapter(Recording)


def _to_domain(row: ImportedRunRow) -> ImportedRun:
    return ImportedRun(
        run_id=row.run_id,
        run_trip_id=row.run_trip_id,
        created_at=row.created_at,
        recording=_recording.validate_python(row.recording),
    )


class RunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_idempotency_key(self, key_hash: str) -> None:
        key = int.from_bytes(bytes.fromhex(key_hash[:16]), signed=True)
        await self.session.execute(select(func.pg_advisory_xact_lock(key)))

    async def find_run(
        self, run_id: str, run_trip_id: str | None = None
    ) -> ImportedRun | None:
        stmt = select(ImportedRunRow).where(ImportedRunRow.run_id == run_id)
        if run_trip_id is not None:
            stmt = stmt.where(ImportedRunRow.run_trip_id == run_trip_id)
        row = await self.session.scalar(stmt)
        return _to_domain(row) if row is not None else None

    async def find_by_key(self, key_hash: str) -> ImportedRun | None:
        row = await self.session.scalar(
            select(ImportedRunRow).where(
                ImportedRunRow.idempotency_key_hash == key_hash
            )
        )
        return _to_domain(row) if row is not None else None

    async def list_analytics(
        self, route_id: str | None, bus_id: str | None
    ) -> list[ImportedRun]:
        run = ImportedRunRow
        query = select(run).order_by(run.created_at.desc(), run.run_id.desc())
        if route_id is not None:
            query = query.where(
                run.recording["plan"]["route_id"].as_string() == route_id
            )
        if bus_id is not None:
            query = query.where(run.recording["track"]["bus_id"].as_string() == bus_id)
        rows = await self.session.scalars(query)
        return [_to_domain(row) for row in rows]

    async def list_archive(
        self, flt: RunFilter, cursor: tuple[datetime, str] | None, limit: int
    ) -> list[ImportedRun]:
        if (
            flt.source == "simulation"
            or flt.state not in (None, "completed")
            or flt.bus_count not in (None, 1)
            or flt.scenario_kind is not None
        ):
            return []
        run = ImportedRunRow
        stmt = select(run)
        if flt.created_from is not None:
            stmt = stmt.where(run.created_at >= flt.created_from)
        if flt.created_to is not None:
            stmt = stmt.where(run.created_at < flt.created_to)
        if flt.route_id is not None:
            stmt = stmt.where(
                run.recording["plan"]["route_id"].as_string() == flt.route_id
            )
        if flt.bus_id is not None:
            stmt = stmt.where(
                run.recording["track"]["bus_id"].as_string() == flt.bus_id
            )
        if cursor is not None:
            stmt = stmt.where(tuple_(run.created_at, run.run_id) < tuple_(*cursor))
        rows = await self.session.scalars(
            stmt.order_by(run.created_at.desc(), run.run_id.desc()).limit(limit)
        )
        return [_to_domain(row) for row in rows]

    async def save_import(
        self,
        *,
        run_id: str,
        run_trip_id: str,
        key_hash: str | None,
        recording: Recording,
    ) -> ImportedRun:
        stmt = (
            insert(ImportedRunRow)
            .values(
                run_id=run_id,
                run_trip_id=run_trip_id,
                idempotency_key_hash=key_hash,
                recording=_recording.dump_python(recording, mode="json"),
            )
            .on_conflict_do_nothing(
                index_elements=[ImportedRunRow.idempotency_key_hash]
            )
            .returning(ImportedRunRow.created_at)
        )
        created_at = await self.session.scalar(stmt)
        if created_at is not None:
            return ImportedRun(run_id, run_trip_id, created_at, recording)
        previous = await self.find_by_key(key_hash) if key_hash is not None else None
        if previous is None:
            msg = "An import conflicted with a missing idempotency key"
            raise RuntimeError(msg)
        return previous
