from dataclasses import replace
from hashlib import sha256
from itertools import pairwise
from uuid import uuid4

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.modules.route_deviations.control import analyse_route
from app.modules.runs.domain import (
    Episode,
    ImportedRun,
    RecordedAssignment,
    RecordedTrip,
    Recording,
    RouteResult,
    StopPassage,
    StopResult,
    TrackImport,
    VisitResult,
)
from app.modules.runs.repository import RunRepository
from app.modules.runs.simulation import SimulationRun, SimulationTrip
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.stop_control.control import analyse_stops
from app.modules.trip_plans.domain import ResolvedTripPlan
from app.modules.trip_plans.service import TripPlanService
from app.modules.trip_verdict.service import decide_trip


def _replay(run: ImportedRun, track: TrackImport) -> ImportedRun:
    if run.recording.track != track:
        code = "idempotency_conflict"
        raise EntityConflictError(code)
    return run


def _imported_trip(run: ImportedRun) -> RecordedTrip:
    recording = run.recording
    start, end = recording.track.bounds
    return RecordedTrip(
        assignment=RecordedAssignment(
            run.run_id, run.run_trip_id, recording.track.bus_id, recording.plan
        ),
        state="completed",
        rules=recording.track.rules,
        route=recording.route,
        stops=recording.stops,
        actual_start=start,
        actual_end=end,
        observed_from=start,
        observed_to=end,
        decision=recording.decision,
        reference_verdict=None,
    )


def _find_simulation_trip(run: SimulationRun, run_trip_id: str) -> SimulationTrip:
    for trip in run.trips:
        if trip.assignment.run_trip_id == run_trip_id:
            return trip
    code = "run_trip_not_found"
    raise EntityNotFoundError(code)


def _scheduled_stops(plan: ResolvedTripPlan) -> StopResult:
    visits = tuple(
        VisitResult(visit.visit_id, visit.stop_id, visit.planned_at, "pending")
        for visit in plan.visits
    )
    return StopResult(
        visits, confirmed_count=0, planned_count=len(visits), confirmed_fraction=0
    )


def simulation_episodes(trip: SimulationTrip) -> tuple[Episode, ...]:
    episodes = trip.results.route.episodes if trip.results is not None else ()
    if trip.state == "running" and episodes:
        *closed, latest = episodes
        if latest.end_reason == "trip_ended":
            # M4 closes the trailing episode at the end of the recorded GPS prefix.
            ongoing = replace(latest, ended_at=None, duration_s=None, end_reason=None)
            return (*closed, ongoing)
    return episodes


def _simulation_trip(run: SimulationRun, trip: SimulationTrip) -> RecordedTrip:
    plan = trip.assignment.plan
    rules = run.settings.rules
    results = trip.results
    route = RouteResult(
        results.route.distances if results is not None else (),
        simulation_episodes(trip),
    )

    if results is not None:
        stops = results.stops
    elif trip.state == "scheduled":
        stops = _scheduled_stops(plan)
    else:
        stops = analyse_stops(plan, (), rules)
    return RecordedTrip(
        assignment=RecordedAssignment(
            run.run_id, trip.assignment.run_trip_id, trip.assignment.bus_id, plan
        ),
        state=trip.state,
        rules=rules,
        route=route,
        stops=stops,
        actual_start=trip.actual_start,
        actual_end=trip.actual_end,
        observed_from=trip.observed_from,
        observed_to=trip.observed_to,
        decision=results.decision if results is not None else None,
        reference_verdict=results.reference.verdict
        if results is not None and results.reference is not None
        else None,
    )


class RunService:
    def __init__(
        self,
        repository: RunRepository,
        plans: TripPlanService,
        simulations: SimulationRepository,
    ) -> None:
        self.repository = repository
        self.plans = plans
        self.simulations = simulations

    async def import_track(self, track: TrackImport, key: str | None) -> ImportedRun:
        if not track.observations or any(
            current.observed_at < previous.observed_at
            for previous, current in pairwise(track.observations)
        ):
            code = "invalid_track"
            raise DomainValidationError(code)
        key_hash = sha256(key.encode()).hexdigest() if key is not None else None
        if key_hash is not None:
            await self.repository.lock_idempotency_key(key_hash)
            if await self.simulations.find_by_key(key_hash) is not None:
                code = "idempotency_conflict"
                raise EntityConflictError(code)
            previous = await self.repository.find_by_key(key_hash)
            if previous is not None:
                return _replay(previous, track)

        plan = await self.plans.get_resolved_trip_plan(track.trip_id)
        if plan.plan_version != track.plan_version:
            code = "plan_version_mismatch"
            raise EntityConflictError(code)
        route = analyse_route(plan, track.observations, track.rules)
        stops = analyse_stops(plan, track.observations, track.rules)
        recording = Recording(
            plan, track, route, stops, decide_trip(track.rules, route, stops)
        )
        run = await self.repository.save_import(
            run_id=uuid4().hex,
            run_trip_id=uuid4().hex,
            key_hash=key_hash,
            recording=recording,
        )
        return _replay(run, track)

    async def get_run(self, run_id: str, run_trip_id: str | None = None) -> ImportedRun:
        run = await self.repository.find_run(run_id, run_trip_id)
        if run is None:
            code = "run_not_found" if run_trip_id is None else "run_trip_not_found"
            raise EntityNotFoundError(code)
        return run

    async def get_recorded_trip(self, run_id: str, run_trip_id: str) -> RecordedTrip:
        simulation = await self.simulations.find_run(run_id)
        if simulation is None:
            return _imported_trip(await self.get_run(run_id, run_trip_id))
        return _simulation_trip(
            simulation, _find_simulation_trip(simulation, run_trip_id)
        )

    async def get_recorded_plan(
        self, run_id: str, run_trip_id: str
    ) -> ResolvedTripPlan:
        simulation = await self.simulations.find_run(run_id)
        if simulation is not None:
            return _find_simulation_trip(simulation, run_trip_id).assignment.plan
        return (await self.get_run(run_id, run_trip_id)).recording.plan

    async def list_stop_passages(self, run_id: str, stop_id: str) -> list[StopPassage]:
        simulation = await self.simulations.find_run(run_id)
        trips = (
            [_simulation_trip(simulation, trip) for trip in simulation.trips]
            if simulation is not None
            else [_imported_trip(await self.get_run(run_id))]
        )
        return sorted(
            (
                StopPassage(trip.assignment, visit)
                for trip in trips
                for visit in trip.stops.visits
                if visit.stop_id == stop_id
            ),
            key=lambda passage: (passage.visit.planned_at, passage.assignment.bus_id),
        )
