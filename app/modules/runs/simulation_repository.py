from collections.abc import Sequence

from pydantic import TypeAdapter
from sqlalchemy import select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.modules.runs.domain import Observation
from app.modules.runs.models import (
    SimulationGpsPointRow,
    SimulationReferenceSampleRow,
    SimulationRunRow,
    SimulationTripRow,
)
from app.modules.runs.simulation import (
    GpsPoint,
    ReferenceSample,
    SimulationAssignment,
    SimulationRun,
    SimulationSettings,
    SimulationTrip,
    TripResults,
)

_settings = TypeAdapter(SimulationSettings)
_assignment = TypeAdapter(SimulationAssignment)
_results = TypeAdapter(TripResults)
_observation = TypeAdapter(Observation)
_reference = TypeAdapter(ReferenceSample)


def _to_trip(row: SimulationTripRow) -> SimulationTrip:
    return SimulationTrip(
        _assignment.validate_python(row.assignment),
        row.state,
        row.actual_start,
        row.actual_end,
        row.observed_from,
        row.observed_to,
        _results.validate_python(row.results) if row.results is not None else None,
        row.last_seq,
    )


def _to_run(row: SimulationRunRow) -> SimulationRun:
    return SimulationRun(
        row.run_id,
        row.state,
        row.created_at,
        _settings.validate_python(row.settings),
        tuple(map(_to_trip, row.trips)),
        row.recorded_from,
        row.recorded_to,
        row.revision,
        row.source_run_id,
    )


class SimulationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def running_ids(self) -> list[str]:
        ids = await self.session.scalars(
            select(SimulationRunRow.run_id).where(SimulationRunRow.state == "running")
        )
        return list(ids)

    async def find_by_key(self, key_hash: str) -> SimulationRun | None:
        stmt = (
            select(SimulationRunRow)
            .where(SimulationRunRow.idempotency_key_hash == key_hash)
            .options(joinedload(SimulationRunRow.trips))
        )
        row = (await self.session.scalars(stmt)).unique().one_or_none()
        return _to_run(row) if row is not None else None

    async def find_run(
        self, run_id: str, *, for_update: bool = False
    ) -> SimulationRun | None:
        if for_update:
            await self.session.execute(
                select(SimulationRunRow.id)
                .where(SimulationRunRow.run_id == run_id)
                .with_for_update()
            )
        stmt = (
            select(SimulationRunRow)
            .where(SimulationRunRow.run_id == run_id)
            .options(joinedload(SimulationRunRow.trips))
        )
        row = (await self.session.scalars(stmt)).unique().one_or_none()
        return _to_run(row) if row is not None else None

    async def list_all(self) -> list[SimulationRun]:
        stmt = (
            select(SimulationRunRow)
            .options(joinedload(SimulationRunRow.trips))
            .order_by(
                SimulationRunRow.created_at.desc(), SimulationRunRow.run_id.desc()
            )
        )
        rows = (await self.session.scalars(stmt)).unique().all()
        return [_to_run(row) for row in rows]

    async def create_run(
        self,
        run_id: str,
        key_hash: str | None,
        settings: SimulationSettings,
        assignments: tuple[SimulationAssignment, ...],
        *,
        source_run_id: str | None = None,
    ) -> SimulationRun:
        row = SimulationRunRow(
            run_id=run_id,
            source_run_id=source_run_id,
            idempotency_key_hash=key_hash,
            state="running",
            settings=_settings.dump_python(settings, mode="json"),
            trips=[
                SimulationTripRow(
                    run_trip_id=assignment.run_trip_id,
                    state="scheduled",
                    assignment=_assignment.dump_python(assignment, mode="json"),
                )
                for assignment in assignments
            ],
        )
        self.session.add(row)
        await self.session.flush()
        return _to_run(row)

    async def save_state(self, run: SimulationRun, previous: SimulationRun) -> None:
        await self.session.execute(
            update(SimulationRunRow)
            .where(SimulationRunRow.run_id == run.run_id)
            .values(
                state=run.state,
                recorded_from=run.recorded_from,
                recorded_to=run.recorded_to,
                revision=run.revision,
            )
        )
        for trip, old in zip(run.trips, previous.trips, strict=True):
            if trip == old:
                continue
            await self.session.execute(
                update(SimulationTripRow)
                .where(SimulationTripRow.run_trip_id == trip.assignment.run_trip_id)
                .values(
                    state=trip.state,
                    actual_start=trip.actual_start,
                    actual_end=trip.actual_end,
                    observed_from=trip.observed_from,
                    observed_to=trip.observed_to,
                    last_seq=trip.last_seq,
                    results=(
                        _results.dump_python(trip.results, mode="json")
                        if trip.results is not None
                        else None
                    ),
                )
            )

    async def save_point(self, point: GpsPoint) -> tuple[Observation, bool]:
        stmt = (
            insert(SimulationGpsPointRow)
            .values(
                run_trip_id=point.run_trip_id,
                seq=point.seq,
                observation=_observation.dump_python(point.observation, mode="json"),
            )
            .on_conflict_do_nothing(
                index_elements=[
                    SimulationGpsPointRow.run_trip_id,
                    SimulationGpsPointRow.seq,
                ]
            )
            .returning(SimulationGpsPointRow.observation)
        )
        value = await self.session.scalar(stmt)
        if value is not None:
            return _observation.validate_python(value), True
        value = await self.session.scalar(
            select(SimulationGpsPointRow.observation).where(
                SimulationGpsPointRow.run_trip_id == point.run_trip_id,
                SimulationGpsPointRow.seq == point.seq,
            )
        )
        return _observation.validate_python(value), False

    async def last_points(self, run: SimulationRun) -> dict[str, GpsPoint]:
        latest = (
            select(SimulationGpsPointRow.seq, SimulationGpsPointRow.observation)
            .where(SimulationGpsPointRow.run_trip_id == SimulationTripRow.run_trip_id)
            .order_by(SimulationGpsPointRow.seq.desc())
            .limit(1)
            .lateral()
        )
        rows = await self.session.execute(
            select(SimulationTripRow.run_trip_id, latest.c.seq, latest.c.observation)
            .join(latest, true())
            .where(SimulationTripRow.run_id == run.run_id)
        )
        buses = {
            trip.assignment.run_trip_id: trip.assignment.bus_id for trip in run.trips
        }
        return {
            trip_id: GpsPoint(
                trip_id, buses[trip_id], seq, _observation.validate_python(point)
            )
            for trip_id, seq, point in rows
        }

    async def save_reference_samples(self, samples: list[ReferenceSample]) -> None:
        if samples:
            await self.session.execute(
                insert(SimulationReferenceSampleRow)
                .values(
                    [
                        {
                            "run_trip_id": sample.run_trip_id,
                            "sampled_at": sample.observation.observed_at,
                            "sample": _reference.dump_python(sample, mode="json"),
                        }
                        for sample in samples
                    ]
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        SimulationReferenceSampleRow.run_trip_id,
                        SimulationReferenceSampleRow.sampled_at,
                    ]
                )
            )

    async def read_points(self, run_trip_id: str) -> list[tuple[int, Observation]]:
        points = await self.session.execute(
            select(SimulationGpsPointRow.seq, SimulationGpsPointRow.observation)
            .where(SimulationGpsPointRow.run_trip_id == run_trip_id)
            .order_by(SimulationGpsPointRow.seq)
        )
        return [(seq, _observation.validate_python(point)) for seq, point in points]

    async def read_points_for_trips(
        self, run_trip_ids: Sequence[str]
    ) -> dict[str, list[tuple[int, Observation]]]:
        grouped: dict[str, list[tuple[int, Observation]]] = {
            trip_id: [] for trip_id in run_trip_ids
        }
        if not run_trip_ids:
            return grouped
        rows = await self.session.execute(
            select(
                SimulationGpsPointRow.run_trip_id,
                SimulationGpsPointRow.seq,
                SimulationGpsPointRow.observation,
            )
            .where(SimulationGpsPointRow.run_trip_id.in_(run_trip_ids))
            .order_by(SimulationGpsPointRow.run_trip_id, SimulationGpsPointRow.seq)
        )
        for trip_id, seq, point in rows:
            grouped[trip_id].append((seq, _observation.validate_python(point)))
        return grouped

    async def read_reference(self, run_trip_id: str) -> tuple[ReferenceSample, ...]:
        samples = await self.session.scalars(
            select(SimulationReferenceSampleRow.sample)
            .where(SimulationReferenceSampleRow.run_trip_id == run_trip_id)
            .order_by(SimulationReferenceSampleRow.sampled_at)
        )
        return tuple(_reference.validate_python(sample) for sample in samples)

    async def read_references_for_trips(
        self, run_trip_ids: Sequence[str]
    ) -> dict[str, tuple[ReferenceSample, ...]]:
        grouped: dict[str, list[ReferenceSample]] = {
            trip_id: [] for trip_id in run_trip_ids
        }
        if not run_trip_ids:
            return {}
        rows = await self.session.execute(
            select(
                SimulationReferenceSampleRow.run_trip_id,
                SimulationReferenceSampleRow.sample,
            )
            .where(SimulationReferenceSampleRow.run_trip_id.in_(run_trip_ids))
            .order_by(
                SimulationReferenceSampleRow.run_trip_id,
                SimulationReferenceSampleRow.sampled_at,
            )
        )
        for trip_id, sample in rows:
            grouped[trip_id].append(_reference.validate_python(sample))
        return {trip_id: tuple(samples) for trip_id, samples in grouped.items()}
