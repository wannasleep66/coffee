from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from app.core.errors import EntityNotFoundError
from app.modules.runs.domain import (
    DistanceSample,
    Episode,
    RecordedAssignment,
    TripState,
    VisitResult,
)
from app.modules.runs.service import simulation_episodes
from app.modules.runs.simulation import (
    GpsPoint,
    RunState,
    SimulationRun,
    SimulationTrip,
)
from app.modules.runs.simulation_service import SnapshotReader
from app.modules.trip_plans.domain import Coordinate

type Connection = Literal["waiting", "online", "lost", "finished"]
type EventKind = Literal["deviation", "missed_stop", "early", "late", "gps_gap"]

_RECENT_EVENTS_LIMIT = 50


@dataclass(frozen=True)
class DetectedEvent:
    assignment: RecordedAssignment
    event_id: str
    kind: EventKind
    started_at: datetime
    ended_at: datetime | None
    coordinates: Coordinate | None
    visit_id: str | None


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
