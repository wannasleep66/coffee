from collections import Counter
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, replace
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from app.core.errors import (
    AppError,
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.modules.runs.repository import RunRepository
from app.modules.runs.simulation import (
    Assignment,
    Detour,
    Early,
    Late,
    ScenarioEvent,
    SimulationAssignment,
    SimulationRun,
    SimulationSettings,
)
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.simulator.scenario import generate_scenario
from app.modules.simulator.stream import Path
from app.modules.trip_plans.domain import headway_minutes
from app.modules.trip_plans.graph import build_detour_path
from app.modules.trip_plans.service import TripPlanService


@dataclass(frozen=True)
class SnapshotServices:
    repository: SimulationRepository
    imports: RunRepository
    plans: TripPlanService


type SnapshotReader = Callable[[], AbstractAsyncContextManager[SnapshotServices]]


async def _replay(
    repository: SimulationRepository,
    imports: RunRepository,
    key_hash: str,
    settings: SimulationSettings,
) -> SimulationRun | None:
    previous = await repository.find_by_key(key_hash)
    if (
        previous is not None
        and previous.source_run_id is None
        and previous.settings
        == (
            replace(settings, random_events=None)
            if previous.settings.random_events is None
            else settings
        )
    ):
        return previous
    if previous is not None or await imports.find_by_key(key_hash) is not None:
        code = "idempotency_conflict"
        raise EntityConflictError(code)
    return None


async def _replay_repeat(
    repository: SimulationRepository,
    imports: RunRepository,
    key_hash: str,
    source_run_id: str,
) -> SimulationRun | None:
    previous = await repository.find_by_key(key_hash)
    if previous is not None and previous.source_run_id == source_run_id:
        return previous
    if previous is not None or await imports.find_by_key(key_hash) is not None:
        code = "idempotency_conflict"
        raise EntityConflictError(code)
    return None


def _validate_settings(settings: SimulationSettings) -> None:
    bus_ids = {assignment.bus_id for assignment in settings.assignments}
    if len(bus_ids) != len(settings.assignments):
        code = "invalid_assignment"
        raise DomainValidationError(code)
    scenario_ids = {event.scenario_id for event in settings.scenario}
    if len(scenario_ids) != len(settings.scenario) or any(
        event.bus_id not in bus_ids for event in settings.scenario
    ):
        code = "invalid_scenario"
        raise DomainValidationError(code)


async def _resolve_assignment(
    plans: TripPlanService,
    assignment: Assignment,
    scenario: list[ScenarioEvent],
    preceding_buses: int,
) -> SimulationAssignment:
    plan = await plans.get_resolved_trip_plan(assignment.trip_id)
    if plan.plan_version != assignment.plan_version:
        code = "plan_version_mismatch"
        raise EntityConflictError(code)
    if preceding_buses:
        try:
            plan = plan.shifted(
                timedelta(minutes=preceding_buses * headway_minutes(plan.route_id))
            )
        except OverflowError as exc:
            code = "invalid_assignment"
            raise DomainValidationError(code) from exc
    network = await plans.get_direction_road_network(plan.direction_id)
    visit_ids = {visit.visit_id for visit in plan.visits}
    detours = {}
    bypassed_edges: set[str] = set()
    for event in scenario:
        if isinstance(event, (Early, Late)) and event.visit_id not in visit_ids:
            code = "invalid_scenario"
            raise DomainValidationError(code)
        if isinstance(event, Detour):
            path = build_detour_path(network, event.exit_node_id, event.rejoin_node_id)
            if bypassed_edges.intersection(path.bypassed_edge_ids):
                code = "invalid_scenario"
                raise DomainValidationError(code)
            bypassed_edges.update(path.bypassed_edge_ids)
            detours[event.scenario_id] = path
    resolved = SimulationAssignment(
        uuid4().hex,
        assignment.bus_id,
        plan,
        network,
        detours,
        repeat_forever=assignment.repeat_forever,
    )
    if resolved.repeat_forever and not Path(resolved).closed:
        code = "route_not_closed"
        raise DomainValidationError(code)
    try:
        resolved.departure_at(tuple(scenario))
    except OverflowError as exc:
        code = "invalid_scenario"
        raise DomainValidationError(code) from exc
    return resolved


class SimulationService:
    def __init__(
        self,
        repository: SimulationRepository,
        imports: RunRepository,
        read_snapshot: SnapshotReader,
    ) -> None:
        self.repository = repository
        self.imports = imports
        self.read_snapshot = read_snapshot

    async def find_run(self, run_id: str) -> SimulationRun | None:
        return await self.repository.find_run(run_id)

    async def start(
        self, settings: SimulationSettings, key: str | None
    ) -> SimulationRun:
        key_hash = sha256(key.encode()).hexdigest() if key is not None else None
        assignments: tuple[SimulationAssignment, ...] = ()
        validation_error: AppError | None = None
        async with self.read_snapshot() as snapshot:
            if key_hash is not None:
                previous = await _replay(
                    snapshot.repository,
                    snapshot.imports,
                    key_hash,
                    settings,
                )
                if previous is not None:
                    return previous
            try:
                assignments = await _resolve_assignments(snapshot.plans, settings)
            except AppError as exc:
                validation_error = exc

        # Release the snapshot connection before reserving the key for the write.
        if key_hash is not None:
            await self.imports.lock_idempotency_key(key_hash)
            previous = await _replay(self.repository, self.imports, key_hash, settings)
            if previous is not None:
                return previous
        if validation_error is not None:
            raise validation_error
        return await self._create_run(key_hash, settings, assignments)

    async def repeat(self, source_run_id: str, key: str | None) -> SimulationRun:
        key_hash = sha256(key.encode()).hexdigest() if key is not None else None
        source_run: SimulationRun | None = None
        validation_error: AppError | None = None
        async with self.read_snapshot() as snapshot:
            if key_hash is not None:
                previous = await _replay_repeat(
                    snapshot.repository,
                    snapshot.imports,
                    key_hash,
                    source_run_id,
                )
                if previous is not None:
                    return previous
            source_run = await snapshot.repository.find_run(source_run_id)
            if source_run is None:
                if await snapshot.imports.find_run(source_run_id) is not None:
                    validation_error = EntityConflictError("run_not_repeatable")
                else:
                    validation_error = EntityNotFoundError("run_not_found")

        if key_hash is not None:
            await self.imports.lock_idempotency_key(key_hash)
            previous = await _replay_repeat(
                self.repository, self.imports, key_hash, source_run_id
            )
            if previous is not None:
                return previous
        if validation_error is not None or source_run is None:
            if validation_error is not None:
                raise validation_error
            code = "run_not_found"
            raise EntityNotFoundError(code)
        assignments = tuple(
            replace(trip.assignment, run_trip_id=uuid4().hex)
            for trip in source_run.trips
            if trip.assignment.lap == 1
        )
        return await self._create_run(
            key_hash,
            replace(source_run.settings, random_events=True)
            if source_run.settings.random_events is None
            else source_run.settings,
            assignments,
            source_run_id=source_run_id,
        )

    async def _create_run(
        self,
        key_hash: str | None,
        settings: SimulationSettings,
        assignments: tuple[SimulationAssignment, ...],
        *,
        source_run_id: str | None = None,
    ) -> SimulationRun:
        run_id = uuid4().hex
        generated = (
            generate_scenario(run_id, assignments, settings.motion)
            if settings.random_events
            else ()
        )
        return await self.repository.create_run(
            run_id,
            key_hash,
            settings,
            assignments,
            source_run_id=source_run_id,
            generated_scenario=generated,
        )


async def _resolve_assignments(
    plans: TripPlanService, settings: SimulationSettings
) -> tuple[SimulationAssignment, ...]:
    _validate_settings(settings)
    scenario_by_bus: dict[str, list[ScenarioEvent]] = {
        assignment.bus_id: [] for assignment in settings.assignments
    }
    for event in settings.scenario:
        scenario_by_bus[event.bus_id].append(event)
    assignments = []
    count_by_trip: Counter[str] = Counter()
    for assignment in settings.assignments:
        resolved = await _resolve_assignment(
            plans,
            assignment,
            scenario_by_bus[assignment.bus_id],
            count_by_trip[assignment.trip_id],
        )
        assignments.append(resolved)
        count_by_trip[assignment.trip_id] += 1
    return tuple(assignments)
