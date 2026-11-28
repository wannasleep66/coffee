import base64
import json
from dataclasses import dataclass
from datetime import datetime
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
    Analytics,
    AnalyticsTrip,
    Comparison,
    DetectedEvent,
    ExportGpsPoint,
    History,
    ImportedRun,
    Observation,
    RecordedAssignment,
    RecordedReferenceEvent,
    RecordedTrip,
    Recording,
    RouteResult,
    RunPage,
    RunSummary,
    ScenarioKind,
    Source,
    StopPassage,
    StopResult,
    Totals,
    TrackImport,
    TripHistory,
    VisitResult,
)
from app.modules.runs.live import (
    compute_gaps,
    simulation_episodes,
    trip_detected_events,
    trip_reference_events,
)
from app.modules.runs.repository import RunRepository
from app.modules.runs.simulation import (
    ReferenceSample,
    RunState,
    SimulationRun,
    SimulationTrip,
)
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.runs.simulation_service import SnapshotReader
from app.modules.stop_control.control import analyse_stops
from app.modules.trip_plans.domain import ResolvedTripPlan
from app.modules.trip_plans.service import TripPlanService
from app.modules.trip_verdict.service import (
    ComparisonSource,
    compare_trip,
    decide_trip,
)


@dataclass(frozen=True)
class RunFilter:
    created_from: datetime | None = None
    created_to: datetime | None = None
    route_id: str | None = None
    bus_id: str | None = None
    bus_count: int | None = None
    state: RunState | None = None
    source: Source | None = None
    scenario_kind: ScenarioKind | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "created_from": (
                self.created_from.isoformat() if self.created_from is not None else None
            ),
            "created_to": (
                self.created_to.isoformat() if self.created_to is not None else None
            ),
            "route_id": self.route_id,
            "bus_id": self.bus_id,
            "bus_count": self.bus_count,
            "state": self.state,
            "source": self.source,
            "scenario_kind": self.scenario_kind,
        }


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


def _simulation_trip(run: SimulationRun, trip: SimulationTrip) -> RecordedTrip:
    plan = trip.assignment.plan
    rules = run.settings.rules
    results = trip.results
    route = RouteResult(
        results.route.distances if results is not None else (),
        simulation_episodes(trip),
        results.route.gaps if results is not None else (),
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


def _encode_cursor(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> dict[str, object]:
    padding = "=" * (-len(cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(cursor + padding).decode("utf-8")
        data = json.loads(decoded)
    except (ValueError, UnicodeDecodeError) as exc:
        code = "invalid_cursor"
        raise DomainValidationError(code) from exc
    if not isinstance(data, dict):
        code = "invalid_cursor"
        raise DomainValidationError(code)
    return data


def _overlaps_window(
    started_at: datetime,
    ended_at: datetime | None,
    from_at: datetime,
    to_at: datetime,
) -> bool:
    if started_at >= to_at:
        return False
    if ended_at is None:
        return True
    if ended_at == started_at:
        return from_at <= started_at < to_at
    return ended_at > from_at


def _build_trip_history(
    recorded: RecordedTrip,
    sequenced_points: list[tuple[int, Observation]],
    bounds: tuple[datetime, datetime] | None,
    window: tuple[datetime, datetime],
    *,
    include_unconfirmed_visits: bool = True,
) -> TripHistory:
    from_at, to_at = window
    assignment = recorded.assignment
    distances = recorded.route.distances
    episodes = recorded.route.episodes
    max_gps_gap_s = recorded.rules.max_gps_gap_s

    points = tuple(
        ExportGpsPoint(assignment, seq, obs)
        for seq, obs in sequenced_points
        if from_at <= obs.observed_at < to_at
    )
    filtered_distances = tuple(
        sample for sample in distances if from_at <= sample.at < to_at
    )
    all_gaps = (
        compute_gaps(assignment, distances, bounds, max_gps_gap_s)
        if bounds is not None
        else ()
    )
    filtered_gaps = tuple(
        gap
        for gap in all_gaps
        if _overlaps_window(gap.from_at, gap.to_at, from_at, to_at)
    )
    filtered_episodes = tuple(
        episode
        for episode in episodes
        if _overlaps_window(episode.started_at, episode.ended_at, from_at, to_at)
    )
    all_events = trip_detected_events(
        recorded,
        bounds,
        include_unconfirmed_visits=include_unconfirmed_visits,
    )
    filtered_events = tuple(
        event
        for event in all_events
        if _overlaps_window(event.started_at, event.ended_at, from_at, to_at)
    )
    return TripHistory(
        assignment=assignment,
        points=points,
        distances=filtered_distances,
        gaps=filtered_gaps,
        episodes=filtered_episodes,
        events=filtered_events,
    )


def _compare_simulation_trip(
    run: SimulationRun,
    trip: SimulationTrip,
    reference_samples: tuple[ReferenceSample, ...],
) -> Comparison:
    recorded = _simulation_trip(run, trip)
    assignment = recorded.assignment
    rules = run.settings.rules
    if not reference_samples:
        return compare_trip(
            assignment,
            rules,
            ComparisonSource(recorded.decision, None, (), (), recorded.stops.visits),
            available=False,
        )
    results = trip.results
    bounds = (
        (trip.actual_start, trip.actual_end or run.simulation_at)
        if trip.actual_start is not None
        else None
    )
    detected = trip_detected_events(
        recorded,
        bounds,
        include_unconfirmed_visits=results is not None,
    )
    reference_events = trip_reference_events(assignment, reference_samples)
    return compare_trip(
        assignment,
        rules,
        ComparisonSource(
            recorded.decision,
            results.reference if results is not None else None,
            reference_events,
            detected,
            recorded.stops.visits,
        ),
        available=True,
    )


def _match_simulation_run(sim: SimulationRun, flt: RunFilter) -> RunSummary | None:
    route_ids = tuple(
        dict.fromkeys(trip.assignment.plan.route_id for trip in sim.trips)
    )
    bus_ids = {trip.assignment.bus_id for trip in sim.trips}
    checks = (
        flt.source in (None, "simulation"),
        flt.created_from is None or sim.created_at >= flt.created_from,
        flt.created_to is None or sim.created_at < flt.created_to,
        flt.state is None or sim.state == flt.state,
        flt.route_id is None or flt.route_id in route_ids,
        flt.bus_id is None or flt.bus_id in bus_ids,
        flt.bus_count is None or len(sim.trips) == flt.bus_count,
        flt.scenario_kind is None
        or any(event.kind == flt.scenario_kind for event in sim.settings.scenario),
    )
    if not all(checks):
        return None
    return RunSummary(
        run_id=sim.run_id,
        source="simulation",
        state=sim.state,
        created_at=sim.created_at,
        route_ids=route_ids,
        bus_count=len(sim.trips),
    )


def _match_imported_run(imp: ImportedRun, flt: RunFilter) -> RunSummary | None:
    imp_route_id = imp.recording.plan.route_id
    checks = (
        flt.source in (None, "import") and flt.scenario_kind is None,
        flt.created_from is None or imp.created_at >= flt.created_from,
        flt.created_to is None or imp.created_at < flt.created_to,
        flt.state in (None, "completed"),
        flt.route_id is None or imp_route_id == flt.route_id,
        flt.bus_id is None or imp.recording.track.bus_id == flt.bus_id,
        flt.bus_count in (None, 1),
    )
    if not all(checks):
        return None
    return RunSummary(
        run_id=imp.run_id,
        source="import",
        state="completed",
        created_at=imp.created_at,
        route_ids=(imp_route_id,),
        bus_count=1,
    )


def _parse_run_cursor(
    cursor: str | None, filter_state: dict[str, object]
) -> tuple[datetime, str] | None:
    if cursor is None:
        return None
    data = _decode_cursor(cursor)
    if (
        data.get("kind") != "runs"
        or data.get("filters") != filter_state
        or not isinstance(data.get("created_at"), str)
        or not isinstance(data.get("run_id"), str)
    ):
        code = "invalid_cursor"
        raise DomainValidationError(code)
    try:
        cursor_dt = datetime.fromisoformat(str(data["created_at"]))
    except ValueError as exc:
        code = "invalid_cursor"
        raise DomainValidationError(code) from exc
    if cursor_dt.tzinfo is None:
        code = "invalid_cursor"
        raise DomainValidationError(code)
    return (cursor_dt, str(data["run_id"]))


def _parse_analytics_cursor(
    cursor: str | None, filter_state: dict[str, object]
) -> tuple[str, str] | None:
    if cursor is None:
        return None
    data = _decode_cursor(cursor)
    if (
        data.get("kind") != "analytics"
        or data.get("filters") != filter_state
        or not isinstance(data.get("run_id"), str)
        or not isinstance(data.get("run_trip_id"), str)
    ):
        code = "invalid_cursor"
        raise DomainValidationError(code)
    return (str(data["run_id"]), str(data["run_trip_id"]))


def _aggregate_analytics(
    simulations: list[SimulationRun],
    imports: list[ImportedRun],
    references_by_trip: dict[str, tuple[ReferenceSample, ...]],
    route_id: str | None,
    bus_id: str | None,
) -> tuple[Totals, list[AnalyticsTrip]]:
    completed = passed = failed = deviations = matched = missed = false_positive = 0
    items: list[AnalyticsTrip] = []

    for sim_run in simulations:
        for trip in sim_run.trips:
            plan = trip.assignment.plan
            if route_id is not None and plan.route_id != route_id:
                continue
            if bus_id is not None and trip.assignment.bus_id != bus_id:
                continue
            recorded = _simulation_trip(sim_run, trip)
            completed += recorded.state == "completed"
            if recorded.decision is not None:
                passed += recorded.decision.verdict == "pass"
                failed += recorded.decision.verdict == "fail"
            trip_deviations = len(recorded.route.episodes)
            deviations += trip_deviations
            samples = references_by_trip.get(trip.assignment.run_trip_id, ())
            comp = _compare_simulation_trip(sim_run, trip, samples)
            matched += sum(m.status == "matched" for m in comp.matches)
            missed += sum(m.status == "missed" for m in comp.matches)
            false_positive += sum(m.status == "false_positive" for m in comp.matches)
            items.append(
                AnalyticsTrip(
                    assignment=recorded.assignment,
                    verdict=(
                        recorded.decision.verdict
                        if recorded.decision is not None
                        else None
                    ),
                    deviations=trip_deviations,
                    confirmed_fraction=recorded.stops.confirmed_fraction,
                )
            )

    for imp_run in imports:
        plan = imp_run.recording.plan
        if route_id is not None and plan.route_id != route_id:
            continue
        if bus_id is not None and imp_run.recording.track.bus_id != bus_id:
            continue
        recorded = _imported_trip(imp_run)
        completed += 1
        if recorded.decision is not None:
            passed += recorded.decision.verdict == "pass"
            failed += recorded.decision.verdict == "fail"
        trip_deviations = len(recorded.route.episodes)
        deviations += trip_deviations
        items.append(
            AnalyticsTrip(
                assignment=recorded.assignment,
                verdict=(
                    recorded.decision.verdict if recorded.decision is not None else None
                ),
                deviations=trip_deviations,
                confirmed_fraction=recorded.stops.confirmed_fraction,
            )
        )

    items.sort(key=lambda item: (item.assignment.run_id, item.assignment.run_trip_id))
    return (
        Totals(
            completed=completed,
            passed=passed,
            failed=failed,
            deviations=deviations,
            matched=matched,
            missed=missed,
            false_positive=false_positive,
        ),
        items,
    )


class RunService:
    def __init__(
        self,
        repository: RunRepository,
        plans: TripPlanService,
        simulations: SimulationRepository,
        read_snapshot: SnapshotReader | None = None,
    ) -> None:
        self.repository = repository
        self.plans = plans
        self.simulations = simulations
        self.read_snapshot = read_snapshot

    async def _load_all_runs(
        self,
    ) -> tuple[list[SimulationRun], list[ImportedRun]]:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                return (
                    await snapshot.repository.list_all(),
                    await snapshot.imports.list_all(),
                )
        return (
            await self.simulations.list_all(),
            await self.repository.list_all(),
        )

    async def _resolve_run_or_import(
        self, run_id: str, run_trip_id: str | None = None
    ) -> tuple[SimulationRun | None, ImportedRun | None]:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                sim = await snapshot.repository.find_run(run_id)
                if sim is not None:
                    return sim, None
                imp = await snapshot.imports.find_run(run_id, run_trip_id)
                if imp is None and run_trip_id is not None:
                    exists = await snapshot.imports.find_run(run_id) is not None
                    code = "run_trip_not_found" if exists else "run_not_found"
                    raise EntityNotFoundError(code)
                if imp is None:
                    code = "run_not_found"
                    raise EntityNotFoundError(code)
                return None, imp

        sim = await self.simulations.find_run(run_id)
        if sim is not None:
            return sim, None
        imp = await self.repository.find_run(run_id, run_trip_id)
        if imp is None and run_trip_id is not None:
            exists = await self.repository.find_run(run_id) is not None
            code = "run_trip_not_found" if exists else "run_not_found"
            raise EntityNotFoundError(code)
        if imp is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        return None, imp

    async def _read_sim_with_points(
        self, run_id: str, run_trip_id: str | None = None
    ) -> tuple[
        SimulationRun | None,
        tuple[SimulationTrip, ...],
        dict[str, list[tuple[int, Observation]]],
        ImportedRun | None,
    ]:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                sim = await snapshot.repository.find_run(run_id)
                if sim is not None:
                    trips = (
                        (_find_simulation_trip(sim, run_trip_id),)
                        if run_trip_id is not None
                        else sim.trips
                    )
                    pts = await snapshot.repository.read_points_for_trips(
                        [t.assignment.run_trip_id for t in trips]
                    )
                    return sim, trips, pts, None
        else:
            sim = await self.simulations.find_run(run_id)
            if sim is not None:
                trips = (
                    (_find_simulation_trip(sim, run_trip_id),)
                    if run_trip_id is not None
                    else sim.trips
                )
                pts = await self.simulations.read_points_for_trips(
                    [t.assignment.run_trip_id for t in trips]
                )
                return sim, trips, pts, None

        _, imp = await self._resolve_run_or_import(run_id, run_trip_id)
        return None, (), {}, imp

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

    async def list_runs(
        self,
        flt: RunFilter,
        *,
        limit: int = 50,
        cursor: str | None = None,
    ) -> RunPage:
        if (
            flt.created_from is not None
            and flt.created_to is not None
            and flt.created_from >= flt.created_to
        ):
            code = "invalid_interval"
            raise DomainValidationError(code)

        filter_state = flt.to_dict()
        cursor_pos = _parse_run_cursor(cursor, filter_state)
        simulations, imports = await self._load_all_runs()

        summaries = [
            summary
            for sim in simulations
            if (summary := _match_simulation_run(sim, flt)) is not None
        ]
        summaries.extend(
            summary
            for imp in imports
            if (summary := _match_imported_run(imp, flt)) is not None
        )
        summaries.sort(key=lambda item: (item.created_at, item.run_id), reverse=True)
        if cursor_pos is not None:
            summaries = [
                item
                for item in summaries
                if (item.created_at, item.run_id) < cursor_pos
            ]

        page_items = tuple(summaries[:limit])
        next_cursor: str | None = None
        if len(summaries) > limit and page_items:
            last = page_items[-1]
            next_cursor = _encode_cursor(
                {
                    "kind": "runs",
                    "filters": filter_state,
                    "created_at": last.created_at.isoformat(),
                    "run_id": last.run_id,
                }
            )
        return RunPage(items=page_items, next_cursor=next_cursor)

    async def get_history(
        self,
        run_id: str,
        from_at: datetime,
        to_at: datetime,
        run_trip_id: str | None = None,
    ) -> History:
        if from_at >= to_at:
            code = "invalid_interval"
            raise DomainValidationError(code)

        simulation, trips, points_by_trip, imported = await self._read_sim_with_points(
            run_id, run_trip_id
        )
        if simulation is not None:
            trip_histories: list[TripHistory] = []
            for trip in trips:
                recorded = _simulation_trip(simulation, trip)
                sequenced = points_by_trip.get(recorded.assignment.run_trip_id, [])
                bounds = (
                    (trip.actual_start, trip.actual_end or simulation.simulation_at)
                    if trip.actual_start is not None
                    else None
                )
                trip_histories.append(
                    _build_trip_history(
                        recorded,
                        sequenced,
                        bounds,
                        (from_at, to_at),
                        include_unconfirmed_visits=trip.results is not None,
                    )
                )
            return History(
                from_at=from_at,
                to_at=to_at,
                trips=tuple(trip_histories),
            )

        if imported is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        recorded_imp = _imported_trip(imported)
        sequenced = list(enumerate(imported.recording.track.observations, start=1))
        history_item = _build_trip_history(
            recorded_imp,
            sequenced,
            imported.recording.track.bounds,
            (from_at, to_at),
        )
        return History(from_at=from_at, to_at=to_at, trips=(history_item,))

    async def get_comparison(self, run_id: str, run_trip_id: str) -> Comparison:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                simulation = await snapshot.repository.find_run(run_id)
                if simulation is not None:
                    trip = _find_simulation_trip(simulation, run_trip_id)
                    samples = await snapshot.repository.read_reference(run_trip_id)
                    return _compare_simulation_trip(simulation, trip, samples)
                imported = await snapshot.imports.find_run(run_id, run_trip_id)
        else:
            simulation = await self.simulations.find_run(run_id)
            if simulation is not None:
                trip = _find_simulation_trip(simulation, run_trip_id)
                samples = await self.simulations.read_reference(run_trip_id)
                return _compare_simulation_trip(simulation, trip, samples)
            imported = await self.repository.find_run(run_id, run_trip_id)

        if imported is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        recording = imported.recording
        assignment = RecordedAssignment(
            imported.run_id,
            imported.run_trip_id,
            recording.track.bus_id,
            recording.plan,
        )
        return compare_trip(
            assignment,
            recording.track.rules,
            ComparisonSource(recording.decision, None, (), (), recording.stops.visits),
            available=False,
        )

    async def _load_analytics_sources(
        self,
        run_id: str | None,
        route_id: str | None,
        bus_id: str | None,
    ) -> tuple[
        list[SimulationRun],
        list[ImportedRun],
        dict[str, tuple[ReferenceSample, ...]],
    ]:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                if run_id is not None:
                    sim = await snapshot.repository.find_run(run_id)
                    simulations = [sim] if sim is not None else []
                    imp = await snapshot.imports.find_run(run_id)
                    imports = [imp] if imp is not None else []
                else:
                    simulations = await snapshot.repository.list_all()
                    imports = await snapshot.imports.list_all()
                sim_trip_ids = [
                    trip.assignment.run_trip_id
                    for sim_run in simulations
                    for trip in sim_run.trips
                    if (route_id is None or trip.assignment.plan.route_id == route_id)
                    and (bus_id is None or trip.assignment.bus_id == bus_id)
                ]
                references_by_trip = (
                    await snapshot.repository.read_references_for_trips(sim_trip_ids)
                )
                return simulations, imports, references_by_trip

        if run_id is not None:
            sim = await self.simulations.find_run(run_id)
            simulations = [sim] if sim is not None else []
            imp = await self.repository.find_run(run_id)
            imports = [imp] if imp is not None else []
        else:
            simulations = await self.simulations.list_all()
            imports = await self.repository.list_all()
        sim_trip_ids = [
            trip.assignment.run_trip_id
            for sim_run in simulations
            for trip in sim_run.trips
            if (route_id is None or trip.assignment.plan.route_id == route_id)
            and (bus_id is None or trip.assignment.bus_id == bus_id)
        ]
        references_by_trip = await self.simulations.read_references_for_trips(
            sim_trip_ids
        )
        return simulations, imports, references_by_trip

    async def get_analytics(
        self,
        *,
        run_id: str | None = None,
        route_id: str | None = None,
        bus_id: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> Analytics:
        filter_state: dict[str, object] = {
            "run_id": run_id,
            "route_id": route_id,
            "bus_id": bus_id,
        }
        cursor_pos = _parse_analytics_cursor(cursor, filter_state)
        simulations, imports, references_by_trip = await self._load_analytics_sources(
            run_id, route_id, bus_id
        )
        totals, items = _aggregate_analytics(
            simulations, imports, references_by_trip, route_id, bus_id
        )
        filtered_items = (
            [
                item
                for item in items
                if (item.assignment.run_id, item.assignment.run_trip_id) > cursor_pos
            ]
            if cursor_pos is not None
            else items
        )
        page_trips = tuple(filtered_items[:limit])
        next_cursor: str | None = None
        if len(filtered_items) > limit and page_trips:
            last = page_trips[-1].assignment
            next_cursor = _encode_cursor(
                {
                    "kind": "analytics",
                    "filters": filter_state,
                    "run_id": last.run_id,
                    "run_trip_id": last.run_trip_id,
                }
            )
        return Analytics(
            totals=totals,
            trips=page_trips,
            next_cursor=next_cursor,
        )

    async def export_gps_points(
        self, run_id: str, run_trip_id: str | None = None
    ) -> list[ExportGpsPoint]:
        simulation, trips, points_by_trip, imported = await self._read_sim_with_points(
            run_id, run_trip_id
        )
        if simulation is not None:
            return [
                ExportGpsPoint(
                    RecordedAssignment(
                        simulation.run_id,
                        trip.assignment.run_trip_id,
                        trip.assignment.bus_id,
                        trip.assignment.plan,
                    ),
                    seq,
                    obs,
                )
                for trip in trips
                for seq, obs in points_by_trip.get(trip.assignment.run_trip_id, [])
            ]

        if imported is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        recording = imported.recording
        assignment = RecordedAssignment(
            imported.run_id,
            imported.run_trip_id,
            recording.track.bus_id,
            recording.plan,
        )
        return [
            ExportGpsPoint(assignment, seq, obs)
            for seq, obs in enumerate(recording.track.observations, start=1)
        ]

    async def export_reference_events(
        self, run_id: str, run_trip_id: str | None = None
    ) -> list[RecordedReferenceEvent]:
        if self.read_snapshot is not None:
            async with self.read_snapshot() as snapshot:
                simulation = await snapshot.repository.find_run(run_id)
                if simulation is not None:
                    trips = (
                        (_find_simulation_trip(simulation, run_trip_id),)
                        if run_trip_id is not None
                        else simulation.trips
                    )
                    references_by_trip = (
                        await snapshot.repository.read_references_for_trips(
                            [t.assignment.run_trip_id for t in trips]
                        )
                    )
                else:
                    await self._resolve_run_or_import(run_id, run_trip_id)
                    return []
        else:
            simulation = await self.simulations.find_run(run_id)
            if simulation is not None:
                trips = (
                    (_find_simulation_trip(simulation, run_trip_id),)
                    if run_trip_id is not None
                    else simulation.trips
                )
                references_by_trip = await self.simulations.read_references_for_trips(
                    [t.assignment.run_trip_id for t in trips]
                )
            else:
                await self._resolve_run_or_import(run_id, run_trip_id)
                return []

        events: list[RecordedReferenceEvent] = []
        for trip in trips:
            assignment = RecordedAssignment(
                simulation.run_id,
                trip.assignment.run_trip_id,
                trip.assignment.bus_id,
                trip.assignment.plan,
            )
            samples = references_by_trip.get(assignment.run_trip_id, ())
            events.extend(trip_reference_events(assignment, samples))
        return events

    async def export_detected_events(
        self, run_id: str, run_trip_id: str | None = None
    ) -> list[DetectedEvent]:
        simulation, imported = await self._resolve_run_or_import(run_id, run_trip_id)
        if simulation is not None:
            trips = (
                (_find_simulation_trip(simulation, run_trip_id),)
                if run_trip_id is not None
                else simulation.trips
            )
            events: list[DetectedEvent] = []
            for trip in trips:
                recorded = _simulation_trip(simulation, trip)
                bounds = (
                    (trip.actual_start, trip.actual_end or simulation.simulation_at)
                    if trip.actual_start is not None
                    else None
                )
                events.extend(
                    trip_detected_events(
                        recorded,
                        bounds,
                        include_unconfirmed_visits=trip.results is not None,
                    )
                )
            return events

        if imported is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        recorded_imp = _imported_trip(imported)
        return list(
            trip_detected_events(
                recorded_imp,
                imported.recording.track.bounds,
            )
        )
