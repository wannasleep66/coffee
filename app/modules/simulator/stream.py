from bisect import bisect_right
from collections.abc import Generator, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from heapq import merge
from itertools import accumulate, pairwise
from math import atan2, cos, degrees, radians, sin, sqrt, tau
from random import Random
from uuid import NAMESPACE_URL, uuid5

from app.modules.route_deviations.control import RouteGeometry
from app.modules.runs.domain import Observation
from app.modules.runs.simulation import (
    Early,
    GpsLoss,
    GpsNoise,
    GpsOutlier,
    GpsPoint,
    IntervalScenario,
    Late,
    ReferenceSample,
    ScenarioEvent,
    SimulationAssignment,
    SimulationEvent,
    SimulationRun,
    SimulationTick,
    SimulationTrip,
    Traffic,
    TripFinished,
    TripStarted,
)
from app.modules.simulator.reference import ReferenceEvents
from app.modules.trip_plans.domain import Coordinate, PlannedStopVisit
from app.modules.trip_plans.graph import EARTH_RADIUS_M

_STEP_S = 1.0
_STOP_APPROACH_M = 15.0


@dataclass(frozen=True)
class Waypoint:
    visit: PlannedStopVisit
    distance_m: float
    target_s: float
    scenario_ids: tuple[str, ...]
    reachable: bool


def _same_position(first: Coordinate, second: Coordinate) -> bool:
    return first[1] == second[1] and (first[0] - second[0]) % 360 == 0


class Path:
    def __init__(self, assignment: SimulationAssignment) -> None:
        coordinates = assignment.plan.geometry.coordinates
        self.detours: dict[str, tuple[float, float]] = {}
        if assignment.detours:
            coordinates, self.detours = _apply_detours(assignment)
        self.coordinates = (
            coordinates[0],
            *(
                end
                for start, end in pairwise(coordinates)
                if not _same_position(start, end)
            ),
        )
        self.geometry = RouteGeometry(self.coordinates)
        self.distances = tuple(accumulate(self.geometry.segment_lengths_m, initial=0.0))
        self.length_m = self.distances[-1]

    @property
    def closed(self) -> bool:
        return self.length_m > 0 and _same_position(
            self.coordinates[0], self.coordinates[-1]
        )

    def position(self, distance_m: float) -> tuple[Coordinate, float | None]:
        if not self.length_m:
            return self.coordinates[0], None
        index = min(
            bisect_right(self.distances, distance_m) - 1,
            len(self.coordinates) - 2,
        )
        start, end = self.coordinates[index : index + 2]
        fraction = (distance_m - self.distances[index]) / (
            self.distances[index + 1] - self.distances[index]
        )
        delta_lon = (end[0] - start[0] + 180) % 360 - 180
        delta_lat = end[1] - start[1]
        longitude = (start[0] + delta_lon * fraction + 180) % 360 - 180
        latitude = start[1] + delta_lat * fraction
        heading = degrees(atan2(delta_lon * cos(radians(latitude)), delta_lat)) % 360
        return (longitude, latitude), heading


def _apply_detours(
    assignment: SimulationAssignment,
) -> tuple[tuple[Coordinate, ...], dict[str, tuple[float, float]]]:
    edges = {edge.edge_id: edge for edge in assignment.network.edges}
    paths = {
        path.bypassed_edge_ids[0]: (key, path)
        for key, path in assignment.detours.items()
    }
    coordinates: list[Coordinate] = []
    spans: dict[str, tuple[int, int]] = {}
    consumed: set[str] = set()
    for edge in assignment.network.edges:
        if not edge.on_plan or edge.edge_id in consumed:
            continue
        entry = paths.get(edge.edge_id)
        edge_ids: tuple[str, ...]
        if entry is None:
            edge_ids = (edge.edge_id,)
        else:
            _, path = entry
            edge_ids = path.detour_edge_ids
            consumed.update(path.bypassed_edge_ids)
        start = max(0, len(coordinates) - 1)
        for edge_id in edge_ids:
            for coordinate in edges[edge_id].geometry.coordinates:
                if not coordinates or not _same_position(coordinate, coordinates[-1]):
                    coordinates.append(coordinate)
        if entry is not None:
            spans[entry[0]] = (start, len(coordinates) - 1)
    geometry = RouteGeometry(tuple(coordinates))
    distances = tuple(accumulate(geometry.segment_lengths_m, initial=0.0))
    return tuple(coordinates), {
        key: (distances[start], distances[end]) for key, (start, end) in spans.items()
    }


def _waypoints(
    path: Path,
    assignment: SimulationAssignment,
    scenario: tuple[ScenarioEvent, ...],
    origin: datetime,
) -> Iterator[Waypoint]:
    progress = 0.0
    for index, visit in enumerate(assignment.plan.visits):
        if (
            assignment.repeat_forever
            and index == len(assignment.plan.visits) - 1
            and index > 0
            and visit.stop_id == assignment.plan.visits[0].stop_id
        ):
            progress = path.length_m
        projection = path.geometry.project(visit.coordinates, from_progress=progress)
        progress = projection.progress_m
        timing = tuple(
            event
            for event in scenario
            if isinstance(event, (Early, Late)) and event.visit_id == visit.visit_id
        )
        offset = sum(
            event.delay_s if isinstance(event, Late) else -event.advance_s
            for event in timing
        )
        yield Waypoint(
            visit,
            progress,
            max(0, (visit.planned_at.astimezone(UTC) - origin).total_seconds() + offset)
            if index
            else 0,
            tuple(event.scenario_id for event in timing),
            projection.distance_m <= _STOP_APPROACH_M,
        )


def _offset(coordinate: Coordinate, distance_m: float, random: Random) -> Coordinate:
    if not distance_m:
        return coordinate
    angle = random.uniform(0, tau)
    lon, lat = coordinate
    degrees_offset = degrees(distance_m / EARTH_RADIUS_M)
    return (
        (lon + degrees_offset * cos(angle) / max(1e-6, cos(radians(lat))) + 180) % 360
        - 180,
        max(-90, min(90, lat + degrees_offset * sin(angle))),
    )


class Bus:
    def __init__(self, run: SimulationRun, assignment: SimulationAssignment) -> None:
        self.assignment = assignment
        self.motion = run.settings.motion
        # Recovery must regenerate the same sequence for runs started before v2.
        self.legacy_stream = run.stream_version == 1
        self.scenario = tuple(
            event for event in run.scenario if event.bus_id == assignment.bus_id
        )
        self.path = Path(assignment)
        self.started_at = assignment.departure_at(self.scenario)
        waypoints = tuple(
            _waypoints(self.path, assignment, self.scenario, self.started_at)
        )
        self.waypoints = (waypoint for waypoint in waypoints if waypoint.reachable)
        self.next_stop = next(self.waypoints, None)
        self.motion_random = Random(f"{assignment.run_trip_id}:motion")  # noqa: S311
        self.gps_random = Random(f"{assignment.run_trip_id}:gps")  # noqa: S311
        self.reference = ReferenceEvents(
            assignment.run_trip_id,
            self.scenario,
            self.path.detours,
            {
                waypoint.visit.visit_id: waypoint.distance_m
                for waypoint in waypoints
                if not waypoint.reachable
            },
        )
        self.distance_m = 0.0
        self.speed_mps = 0.0
        self.dwell_until = 0.0
        self.seq = 0
        outliers = tuple(
            event for event in self.scenario if isinstance(event, GpsOutlier)
        )
        self.outliers = (
            outliers
            if self.legacy_stream
            else tuple(sorted(outliers, key=lambda event: event.offset_s))
        )
        self.outliers_emitted: set[str] = set()

    def move(
        self, elapsed_s: float, dt: float, active: tuple[IntervalScenario, ...]
    ) -> None:
        if elapsed_s <= self.dwell_until:
            return
        motion = self.motion
        remaining = self.path.length_m - self.distance_m
        limit = motion.max_speed_mps
        time_left = 0.0
        if self.next_stop is not None:
            remaining = self.next_stop.distance_m - self.distance_m
            time_left = self.next_stop.target_s - elapsed_s
            if time_left > 0:
                limit = min(limit, remaining / time_left)
        traffic_factor = min(
            (event.speed_factor for event in active if isinstance(event, Traffic)),
            default=1.0,
        )
        variation = self.motion_random.uniform(
            -motion.speed_variation_mps, motion.speed_variation_mps
        )
        target = min(
            min(motion.max_speed_mps, max(limit * 0.1, limit + variation))
            * traffic_factor,
            sqrt(2 * motion.braking_mps2 * remaining),
        )
        if not self.legacy_stream and time_left > 0:
            target = min(target, limit)
        speed = max(
            self.speed_mps - motion.braking_mps2 * dt,
            min(self.speed_mps + motion.acceleration_mps2 * dt, target),
        )
        travelled = min(remaining, (self.speed_mps + speed) * dt / 2)
        if not self.legacy_stream and time_left > 0:
            travelled = min(travelled, remaining * dt / (time_left + dt))
        self.distance_m += travelled
        self.speed_mps = speed if travelled < remaining else 0.0

    def _visit(self, elapsed_s: float) -> tuple[tuple[str, ...], tuple[str, ...]]:
        visits: list[str] = []
        facts: list[str] = []
        while (
            self.next_stop is not None and self.distance_m >= self.next_stop.distance_m
        ):
            stop = self.next_stop
            if self.legacy_stream and elapsed_s < stop.target_s:
                break
            visits.append(stop.visit.visit_id)
            facts.extend(stop.scenario_ids)
            self.next_stop = next(self.waypoints, None)
            self.dwell_until = elapsed_s + self.motion.dwell_s
        return tuple(visits), tuple(facts)

    def _gps(
        self,
        elapsed_s: float,
        actual: Observation,
        active: tuple[IntervalScenario, ...],
    ) -> tuple[GpsPoint | None, tuple[str, ...]]:
        if any(isinstance(event, GpsLoss) for event in active):
            return None, ()
        noise = self.motion.gps_jitter_m + sum(
            event.max_offset_m for event in active if isinstance(event, GpsNoise)
        )
        coordinates = _offset(
            actual.coordinates, self.gps_random.uniform(0, noise), self.gps_random
        )
        facts = []
        for event in self.outliers:
            if (
                event.offset_s <= elapsed_s
                and event.scenario_id not in self.outliers_emitted
            ):
                self.outliers_emitted.add(event.scenario_id)
                facts.append(event.scenario_id)
                coordinates = _offset(coordinates, event.offset_m, self.gps_random)
                if not self.legacy_stream:
                    break
        self.seq += 1
        return GpsPoint(
            self.assignment.run_trip_id,
            self.assignment.bus_id,
            self.seq,
            Observation(
                actual.observed_at, coordinates, actual.speed_mps, actual.heading_deg
            ),
        ), tuple(facts)

    def ticks(self) -> Generator[SimulationTick, None, datetime]:
        trip_id = self.assignment.run_trip_id
        gps_interval = max(
            timedelta(microseconds=1), timedelta(seconds=self.motion.gps_interval_s)
        )
        at = next_gps_at = self.started_at
        traffic_edges = sorted(
            {
                round(bound, 6)
                for event in self.scenario
                if isinstance(event, Traffic)
                for bound in (event.offset_s, event.offset_s + event.duration_s)
            }
        )
        while True:
            elapsed_s = (at - self.started_at).total_seconds()
            active = tuple(
                event
                for event in self.scenario
                if isinstance(event, IntervalScenario) and event.active_at(elapsed_s)
            )
            events: list[SimulationEvent] = []
            if elapsed_s == 0:
                assignment = self.assignment if self.assignment.lap > 1 else None
                events.append(TripStarted(trip_id, at, assignment))
            visits, facts = self._visit(elapsed_s)
            coordinates, heading = self.path.position(self.distance_m)
            actual = Observation(at, coordinates, self.speed_mps, heading)
            finished = self.distance_m >= self.path.length_m and self.next_stop is None
            if at >= next_gps_at or finished:
                point, outliers = self._gps(elapsed_s, actual, active)
                if point is not None:
                    events.append(point)
                facts += outliers
                next_gps_at += gps_interval
            reference_events = self.reference.record(
                self.started_at, actual, self.distance_m, facts, finished=finished
            )
            events.append(ReferenceSample(trip_id, actual, reference_events, visits))
            if finished:
                events.append(TripFinished(trip_id, at, self.seq))
            yield SimulationTick(at, tuple(events))
            if finished:
                return at
            dt = min(_STEP_S, (next_gps_at - at).total_seconds())
            edge_index = bisect_right(traffic_edges, elapsed_s)
            if edge_index < len(traffic_edges):
                dt = min(dt, traffic_edges[edge_index] - elapsed_s)
            step = timedelta(seconds=dt)
            self.move(elapsed_s + step.total_seconds(), step.total_seconds(), active)
            at += step


def _next_lap(
    assignment: SimulationAssignment, started_at: datetime, finished_at: datetime
) -> SimulationAssignment:
    offset = finished_at - started_at
    plan = assignment.plan
    # Recovery derives the same execution ID if it replays the lap boundary.
    return replace(
        assignment,
        run_trip_id=uuid5(NAMESPACE_URL, f"{assignment.run_trip_id}/next-lap").hex,
        lap=assignment.lap + 1,
        plan=replace(
            plan,
            departure_at=plan.departure_at.astimezone(UTC) + offset,
            visits=tuple(
                replace(visit, planned_at=visit.planned_at.astimezone(UTC) + offset)
                for visit in plan.visits
            ),
        ),
    )


def _bus_ticks(run: SimulationRun, trip: SimulationTrip) -> Iterator[SimulationTick]:
    assignment = trip.assignment
    if not assignment.repeat_forever:
        yield from Bus(run, assignment).ticks()
        return
    if (
        trip.state == "completed"
        and trip.actual_start is not None
        and trip.actual_end is not None
    ):
        assignment = _next_lap(assignment, trip.actual_start, trip.actual_end)
    while True:
        bus = Bus(run, assignment)
        finished_at = yield from bus.ticks()
        assignment = _next_lap(assignment, bus.started_at, finished_at)


class Simulator:
    def ticks(self, run: SimulationRun) -> Iterator[SimulationTick]:
        latest = {trip.assignment.bus_id: trip for trip in run.trips}
        return merge(
            *(_bus_ticks(run, trip) for trip in latest.values()),
            key=lambda tick: tick.at,
        )
