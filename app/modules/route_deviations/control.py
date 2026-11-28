from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from math import cos, hypot, radians
from statistics import median
from uuid import uuid4

from app.modules.runs.domain import (
    DistanceSample,
    Episode,
    Observation,
    RouteResult,
    Rules,
)
from app.modules.trip_plans.domain import Coordinate, ResolvedTripPlan
from app.modules.trip_plans.graph import EARTH_RADIUS_M


@dataclass(frozen=True)
class Projection:
    distance_m: float
    progress_m: float


@dataclass(frozen=True)
class ProjectedObservation:
    observation: Observation
    distance_m: float
    progress_m: float


class RouteGeometry:
    def __init__(self, coordinates: tuple[Coordinate, ...]) -> None:
        self.origin = coordinates[0]
        self.longitude_scale = cos(radians(self.origin[1]))
        self.segments: list[tuple[Coordinate, Coordinate, float, float]] = []
        progress = 0.0
        for start, end in pairwise(map(self._to_local, coordinates)):
            vector = (end[0] - start[0], end[1] - start[1])
            length = hypot(*vector)
            if length:
                self.segments.append((start, vector, length, progress))
                progress += length

    @property
    def segment_lengths_m(self) -> tuple[float, ...]:
        return tuple(segment[2] for segment in self.segments)

    def _to_local(self, coordinate: Coordinate) -> Coordinate:
        longitude, latitude = coordinate
        delta_lon = (longitude - self.origin[0] + 180) % 360 - 180
        return (
            radians(delta_lon) * EARTH_RADIUS_M * self.longitude_scale,
            radians(latitude - self.origin[1]) * EARTH_RADIUS_M,
        )

    def project(
        self, coordinate: Coordinate, *, from_progress: float = 0
    ) -> Projection:
        x, y = self._to_local(coordinate)
        nearest = Projection(hypot(x, y), 0) if not self.segments else None
        for start, vector, length, progress in self.segments:
            if progress + length < from_progress:
                continue
            dx, dy = x - start[0], y - start[1]
            vx, vy = vector
            fraction = (dx * vx + dy * vy) / length**2
            lower_bound = max(0, (from_progress - progress) / length)
            fraction = max(lower_bound, min(1, fraction))
            distance = hypot(dx - fraction * vx, dy - fraction * vy)
            if nearest is None or distance < nearest.distance_m:
                nearest = Projection(distance, progress + fraction * length)
        if nearest is None:
            msg = "No route segment covers the requested progress"
            raise RuntimeError(msg)
        return nearest


def _project_track(
    geometry: RouteGeometry,
    observations: tuple[Observation, ...],
    tolerance: float,
) -> list[ProjectedObservation]:
    projected: list[ProjectedObservation] = []
    progress = 0.0
    for point in observations:
        nearest = geometry.project(point.coordinates)
        if nearest.distance_m <= tolerance:
            forward = (
                nearest
                if nearest.progress_m >= progress
                else geometry.project(point.coordinates, from_progress=progress)
            )
            if forward.distance_m <= tolerance:
                progress = forward.progress_m
        projected.append(
            ProjectedObservation(
                point, nearest.distance_m, max(progress, nearest.progress_m)
            )
        )
    return projected


def _find_deviations(
    track: list[ProjectedObservation],
    plan: ResolvedTripPlan,
    visit_progress: list[float],
    rules: Rules,
    *,
    reference: bool,
) -> tuple[Episode, ...]:
    if not visit_progress:
        return ()
    episodes: list[Episode] = []
    first_outside: int | None = None
    confirmed = False
    max_distance = 0.0
    last_inside: int | None = None

    for index, projection in enumerate(track):
        point = projection.observation
        outside = projection.distance_m > rules.route_tolerance_m
        if not reference and not confirmed and index > 0:
            gap = (
                point.observed_at - track[index - 1].observation.observed_at
            ).total_seconds()
            if gap > rules.max_gps_gap_s:
                first_outside = None
                last_inside = None
        if outside and first_outside is None:
            first_outside = index
            max_distance = projection.distance_m
            confirmed = reference
        elif outside:
            confirmed = True
            max_distance = max(max_distance, projection.distance_m)

        is_last = index == len(track) - 1
        if first_outside is not None and confirmed and (not outside or is_last):
            exit_point = track[first_outside].observation
            anchor = first_outside if last_inside is None else last_inside
            position = bisect_right(visit_progress, track[anchor].progress_m) - 1
            position = max(0, min(position, len(visit_progress) - 2))
            episodes.append(
                Episode(
                    event_id=uuid4().hex,
                    from_visit_id=plan.visits[position].visit_id,
                    to_visit_id=plan.visits[
                        min(position + 1, len(visit_progress) - 1)
                    ].visit_id,
                    started_at=exit_point.observed_at,
                    ended_at=point.observed_at,
                    duration_s=(
                        point.observed_at - exit_point.observed_at
                    ).total_seconds(),
                    max_distance_m=max_distance,
                    exit_coordinates=exit_point.coordinates,
                    return_coordinates=None if outside else point.coordinates,
                    end_reason="trip_ended" if outside else "returned",
                )
            )
        if not outside:
            first_outside = None
            confirmed = False
            last_inside = index
    return tuple(episodes)


def _estimate_sample(
    geometry: RouteGeometry, previous: Observation, following: Observation, at: datetime
) -> DistanceSample:
    interval = (following.observed_at - previous.observed_at).total_seconds()
    fraction = (
        (at - previous.observed_at).total_seconds() / interval if interval else 0.5
    )
    lon, lat = previous.coordinates
    next_lon, next_lat = following.coordinates
    delta_lon = (next_lon - lon + 180) % 360 - 180
    coordinates = (
        (lon + fraction * delta_lon + 180) % 360 - 180,
        lat + fraction * (next_lat - lat),
    )
    return DistanceSample(
        at, coordinates, geometry.project(coordinates).distance_m, "estimated"
    )


def _distance_series(
    geometry: RouteGeometry,
    track: list[ProjectedObservation],
    rules: Rules,
) -> tuple[DistanceSample, ...]:
    samples: list[DistanceSample] = []
    intervals = [
        (
            later.observation.observed_at - earlier.observation.observed_at
        ).total_seconds()
        for earlier, later in pairwise(track)
    ]
    covered_intervals = [
        seconds for seconds in intervals if 0 < seconds <= rules.max_gps_gap_s
    ]
    cadence = median(covered_intervals) if covered_intervals else None
    for index, projection in enumerate(track):
        point = projection.observation
        if index > 0:
            previous = track[index - 1].observation
            interval = point.observed_at - previous.observed_at
            midpoint = previous.observed_at + interval / 2
            if intervals[index - 1] > rules.max_gps_gap_s:
                samples.append(DistanceSample(midpoint, None, None, "unconfirmed"))
            elif cadence is not None and intervals[index - 1] >= 2 * cadence:
                samples.append(_estimate_sample(geometry, previous, point, midpoint))
        distance = projection.distance_m
        if (
            0 < index < len(track) - 1
            and distance > rules.route_tolerance_m
            and track[index - 1].distance_m <= rules.route_tolerance_m
            and track[index + 1].distance_m <= rules.route_tolerance_m
        ):
            previous = track[index - 1].observation
            following = track[index + 1].observation
            before = (point.observed_at - previous.observed_at).total_seconds()
            after = (following.observed_at - point.observed_at).total_seconds()
            if max(before, after) <= rules.max_gps_gap_s:
                samples.append(
                    _estimate_sample(geometry, previous, following, point.observed_at)
                )
                continue
        samples.append(
            DistanceSample(point.observed_at, point.coordinates, distance, "observed")
        )
    return tuple(samples)


def analyse_route(
    plan: ResolvedTripPlan, observations: tuple[Observation, ...], rules: Rules
) -> RouteResult:
    return _analyse_route(plan, observations, rules, reference=False)


def analyse_reference_route(
    plan: ResolvedTripPlan, observations: tuple[Observation, ...], rules: Rules
) -> RouteResult:
    return _analyse_route(plan, observations, rules, reference=True)


def _analyse_route(
    plan: ResolvedTripPlan,
    observations: tuple[Observation, ...],
    rules: Rules,
    *,
    reference: bool,
) -> RouteResult:
    geometry = RouteGeometry(plan.geometry.coordinates)
    track = _project_track(geometry, observations, rules.route_tolerance_m)
    visit_progress: list[float] = []
    progress = 0.0
    for visit in plan.visits:
        progress = geometry.project(
            visit.coordinates, from_progress=progress
        ).progress_m
        visit_progress.append(progress)
    return RouteResult(
        distances=() if reference else _distance_series(geometry, track, rules),
        episodes=_find_deviations(
            track, plan, visit_progress, rules, reference=reference
        ),
    )
