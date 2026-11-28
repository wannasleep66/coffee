from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from app.core.errors import EntityNotFoundError
from app.modules.route_deviations.control import RouteGeometry
from app.modules.runs.domain import (
    DetectedEvent,
    DistanceSample,
    Episode,
    EventKind,
    Gap,
    RecordedAssignment,
    RecordedReferenceEvent,
    RecordedTrip,
    TripState,
    VisitResult,
)
from app.modules.runs.simulation import (
    GpsPoint,
    ReferenceSample,
    RunState,
    SimulationRun,
    SimulationTrip,
)
from app.modules.runs.simulation_service import SnapshotReader
from app.modules.trip_plans.domain import Coordinate

type Connection = Literal["waiting", "online", "lost", "finished"]

_RECENT_EVENTS_LIMIT = 50


def simulation_episodes(trip: SimulationTrip) -> tuple[Episode, ...]:
    episodes = trip.results.route.episodes if trip.results is not None else ()
    if trip.state == "running" and episodes:
        *closed, latest = episodes
        if latest.end_reason == "trip_ended":
            # M4 closes the trailing episode at the end of the recorded GPS prefix.
            ongoing = replace(latest, ended_at=None, duration_s=None, end_reason=None)
            return (*closed, ongoing)
    return episodes


@dataclass(frozen=True)
class LiveBus:
    assignment: RecordedAssignment
    state: TripState
    last_point: GpsPoint | None
    connection: Connection


@dataclass(frozen=True)
class OpenEpisode:
    run_trip_id: str
    episode: Episode


@dataclass(frozen=True)
class Dashboard:
    run_id: str
    state: RunState
    simulation_at: datetime
    buses_on_line: int
    open_deviations: int
    passed: int
    failed: int
    recent_events: tuple[DetectedEvent, ...]


@dataclass(frozen=True)
class LiveRun:
    summary: Dashboard
    buses: tuple[LiveBus, ...]
    open_episodes: tuple[OpenEpisode, ...]
    revision: int


def _connection(
    run: SimulationRun, trip: SimulationTrip, point: GpsPoint | None
) -> Connection:
    if trip.state == "scheduled":
        return "waiting"
    if trip.state != "running":
        return "finished"
    last_contact = (
        point.observation.observed_at if point is not None else trip.actual_start
    )
    if (
        last_contact is not None
        and (run.simulation_at - last_contact).total_seconds()
        > run.settings.rules.max_gps_gap_s
    ):
        return "lost"
    return "online" if point is not None else "waiting"


def _visit_event(
    assignment: RecordedAssignment, visit: VisitResult
) -> DetectedEvent | None:
    if visit.status == "missed":
        kind: EventKind = "missed_stop"
    elif visit.schedule_status in {"early", "late"}:
        kind = visit.schedule_status
    else:
        return None
    at = visit.observed_at or visit.planned_at
    return DetectedEvent(
        assignment,
        uuid5(NAMESPACE_URL, f"{assignment.run_trip_id}/{visit.visit_id}/{kind}").hex,
        kind,
        at,
        at,
        next(
            item.coordinates
            for item in assignment.plan.visits
            if item.visit_id == visit.visit_id
        ),
        visit.visit_id,
    )


class LiveRunService:
    def __init__(self, read_snapshot: SnapshotReader) -> None:
        self.read_snapshot = read_snapshot

    async def get(self, run_id: str) -> LiveRun:
        async with self.read_snapshot() as snapshot:
            run = await snapshot.repository.find_run(run_id)
            if run is not None:
                points = await snapshot.repository.last_points(run)
                return _simulation_live(run, points)
            imported = await snapshot.imports.find_run(run_id)
        if imported is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        recording = imported.recording
        track = recording.track
        assignment = RecordedAssignment(
            run_id, imported.run_trip_id, track.bus_id, recording.plan
        )
        last = GpsPoint(
            imported.run_trip_id,
            track.bus_id,
            len(track.observations),
            track.observations[-1],
        )
        events = _detected_events(
            assignment, recording.route.episodes, recording.stops.visits
        )
        events.extend(
            _gps_gap_events(
                assignment,
                recording.route.distances,
                track.bounds,
                track.rules.max_gps_gap_s,
                running=False,
            )
        )
        return LiveRun(
            Dashboard(
                run_id,
                "completed",
                last.observation.observed_at,
                0,
                0,
                int(recording.decision.verdict == "pass"),
                int(recording.decision.verdict == "fail"),
                _recent_events(events),
            ),
            (LiveBus(assignment, "completed", last, "finished"),),
            (),
            0,
        )


def _detected_events(
    assignment: RecordedAssignment,
    episodes: tuple[Episode, ...],
    visits: tuple[VisitResult, ...],
) -> list[DetectedEvent]:
    events = [
        DetectedEvent(
            assignment,
            episode.event_id,
            "deviation",
            episode.started_at,
            episode.ended_at,
            episode.exit_coordinates,
            None,
        )
        for episode in episodes
    ]
    events.extend(
        event
        for visit in visits
        if (event := _visit_event(assignment, visit)) is not None
    )
    return events


def _recent_events(events: list[DetectedEvent]) -> tuple[DetectedEvent, ...]:
    return tuple(
        sorted(
            events, key=lambda event: (event.started_at, event.event_id), reverse=True
        )[:_RECENT_EVENTS_LIMIT]
    )


def _gps_gap_events(
    assignment: RecordedAssignment,
    samples: tuple[DistanceSample, ...],
    bounds: tuple[datetime, datetime],
    threshold_s: float,
    *,
    running: bool,
) -> list[DetectedEvent]:
    start, end = bounds
    first = samples[0].at if samples else end
    intervals: list[tuple[datetime, datetime | None, Coordinate | None]] = [
        (before.at, after.at, before.coordinates)
        for before, marker, after in zip(
            samples, samples[1:], samples[2:], strict=False
        )
        if marker.quality == "unconfirmed"
    ]
    if (first - start).total_seconds() > threshold_s:
        intervals.insert(0, (start, first if samples or not running else None, None))
    if samples and (end - samples[-1].at).total_seconds() > threshold_s:
        last = samples[-1]
        intervals.append((last.at, None if running else end, last.coordinates))
    return [
        DetectedEvent(
            assignment,
            uuid5(
                NAMESPACE_URL, f"{assignment.run_trip_id}/gps_gap/{left.timestamp()}"
            ).hex,
            "gps_gap",
            left,
            right,
            coordinates,
            None,
        )
        for left, right, coordinates in intervals
    ]


def compute_gaps(
    assignment: RecordedAssignment,
    samples: tuple[DistanceSample, ...],
    bounds: tuple[datetime, datetime],
    threshold_s: float,
) -> tuple[Gap, ...]:
    start, end = bounds
    first = samples[0].at if samples else end
    raw_gaps: list[tuple[datetime, datetime, Coordinate | None, Coordinate | None]] = [
        (before.at, after.at, before.coordinates, after.coordinates)
        for before, marker, after in zip(
            samples, samples[1:], samples[2:], strict=False
        )
        if marker.quality == "unconfirmed"
    ]
    if (first - start).total_seconds() > threshold_s:
        raw_gaps.insert(
            0, (start, first, None, samples[0].coordinates if samples else None)
        )
    if samples and (end - samples[-1].at).total_seconds() > threshold_s:
        raw_gaps.append((samples[-1].at, end, samples[-1].coordinates, None))
    if not raw_gaps:
        return ()

    plan = assignment.plan
    geometry = RouteGeometry(plan.geometry.coordinates)
    visit_progress: list[float] = []
    progress = 0.0
    for visit in plan.visits:
        progress = geometry.project(
            visit.coordinates, from_progress=progress
        ).progress_m
        visit_progress.append(progress)

    def _visit_pair(coord: Coordinate | None) -> tuple[str | None, str | None]:
        if coord is None or not visit_progress:
            return None, None
        proj = geometry.project(coord)
        pos = bisect_right(visit_progress, proj.progress_m) - 1
        pos = max(0, min(pos, len(visit_progress) - 2))
        from_v = plan.visits[pos].visit_id
        to_v = plan.visits[min(pos + 1, len(visit_progress) - 1)].visit_id
        return from_v, to_v

    gaps: list[Gap] = []
    for left, right, left_coord, right_coord in raw_gaps:
        from_visit_id, to_visit_id = _visit_pair(left_coord or right_coord)
        if left_coord is None:
            from_visit_id = None
        if right_coord is None:
            to_visit_id = None
        gaps.append(Gap(left, right, from_visit_id, to_visit_id))
    return tuple(gaps)


def trip_detected_events(
    trip: RecordedTrip,
    bounds: tuple[datetime, datetime] | None,
    *,
    include_unconfirmed_visits: bool = True,
) -> tuple[DetectedEvent, ...]:
    assignment = trip.assignment
    completed = trip.state == "completed"
    running = trip.state == "running"
    visits = trip.stops.visits if include_unconfirmed_visits else ()
    filtered_visits = tuple(
        visit for visit in visits if completed or visit.status == "confirmed"
    )
    events = _detected_events(assignment, trip.route.episodes, filtered_visits)
    if bounds is not None:
        events.extend(
            _gps_gap_events(
                assignment,
                trip.route.distances,
                bounds,
                trip.rules.max_gps_gap_s,
                running=running,
            )
        )
    events.sort(key=lambda event: (event.started_at, event.event_id))
    return tuple(events)


def trip_reference_events(
    assignment: RecordedAssignment,
    samples: tuple[ReferenceSample, ...],
) -> tuple[RecordedReferenceEvent, ...]:
    events_by_id: dict[str, RecordedReferenceEvent] = {}
    for sample in samples:
        for event in sample.events:
            events_by_id[event.event_id] = RecordedReferenceEvent(
                assignment=assignment,
                event_id=event.event_id,
                scenario_id=event.scenario_id,
                kind=event.kind,
                started_at=event.started_at,
                ended_at=event.ended_at,
                coordinates=event.coordinates,
                visit_id=event.visit_id,
            )
    return tuple(
        sorted(
            events_by_id.values(),
            key=lambda event: (event.started_at, event.event_id),
        )
    )


def _simulation_live(run: SimulationRun, points: dict[str, GpsPoint]) -> LiveRun:
    buses: list[LiveBus] = []
    open_episodes: list[OpenEpisode] = []
    events: list[DetectedEvent] = []
    passed = failed = 0
    for trip in run.trips:
        assigned = trip.assignment
        assignment = RecordedAssignment(
            run.run_id, assigned.run_trip_id, assigned.bus_id, assigned.plan
        )
        point = points.get(assigned.run_trip_id)
        buses.append(
            LiveBus(assignment, trip.state, point, _connection(run, trip, point))
        )
        episodes = simulation_episodes(trip)
        open_episodes.extend(
            OpenEpisode(assigned.run_trip_id, episode)
            for episode in episodes
            if episode.ended_at is None
        )
        results = trip.results
        decision = results.decision if results is not None else None
        visits = (
            tuple(
                visit
                for visit in results.stops.visits
                if trip.state == "completed" or visit.status == "confirmed"
            )
            if results is not None
            else ()
        )
        events.extend(_detected_events(assignment, episodes, visits))
        if trip.actual_start is not None:
            events.extend(
                _gps_gap_events(
                    assignment,
                    results.route.distances if results is not None else (),
                    (trip.actual_start, trip.actual_end or run.simulation_at),
                    run.settings.rules.max_gps_gap_s,
                    running=trip.state == "running",
                )
            )
        if decision is not None:
            passed += decision.verdict == "pass"
            failed += decision.verdict == "fail"
    return LiveRun(
        Dashboard(
            run.run_id,
            run.state,
            run.simulation_at,
            sum(bus.state == "running" for bus in buses),
            len(open_episodes),
            passed,
            failed,
            _recent_events(events),
        ),
        tuple(buses),
        tuple(open_episodes),
        run.revision,
    )
