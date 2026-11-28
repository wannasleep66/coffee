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
    Gap,
    Observation,
    RouteResult,
    Rules,
)
from app.modules.trip_plans.domain import Coordinate, ResolvedTripPlan
from app.modules.trip_plans.graph import EARTH_RADIUS_M

_MAX_INTERPOLATED_POINTS = 10


@dataclass(frozen=True)
class Projection:
    distance_m: float
    progress_m: float


@dataclass(frozen=True)
class ProjectedObservation:
    observation: Observation
    raw_distance_m: float
    smoothed_distance_m: float
    progress_m: float
    is_outlier: bool = False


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


def _interpolate_coordinates(
    previous: Observation, following: Observation, at: datetime
) -> Coordinate:
    if previous.coordinates == following.coordinates:
        return previous.coordinates
    interval = (following.observed_at - previous.observed_at).total_seconds()
    fraction = (
        (at - previous.observed_at).total_seconds() / interval if interval else 0.5
    )
    lon, lat = previous.coordinates
    next_lon, next_lat = following.coordinates
    delta_lon = (next_lon - lon + 180) % 360 - 180
    return (
        (lon + fraction * delta_lon + 180) % 360 - 180,
        lat + fraction * (next_lat - lat),
    )


def _smoothed_coordinates(
    observations: tuple[Observation, ...],
    index: int,
    max_gap_s: float,
) -> Coordinate:
    point = observations[index]
    if not (0 < index < len(observations) - 1):
        return point.coordinates
    prev_obs = observations[index - 1]
    next_obs = observations[index + 1]
    before = (point.observed_at - prev_obs.observed_at).total_seconds()
    after = (next_obs.observed_at - point.observed_at).total_seconds()
    if max(before, after) > max_gap_s:
        return point.coordinates
    interp = _interpolate_coordinates(prev_obs, next_obs, point.observed_at)
    lon, lat = point.coordinates
    ilon, ilat = interp
    dlon = (ilon - lon + 180) % 360 - 180
    return (
        (lon + 0.5 * dlon + 180) % 360 - 180,
        0.5 * lat + 0.5 * ilat,
    )


def _project_track(
    geometry: RouteGeometry,
    observations: tuple[Observation, ...],
    rules: Rules,
    *,
    reference: bool,
) -> list[ProjectedObservation]:
    raw_projections: list[tuple[Projection, float]] = []
    for index, point in enumerate(observations):
        nearest = geometry.project(point.coordinates)
        if reference:
            smoothed_dist = nearest.distance_m
        else:
            smooth_coord = _smoothed_coordinates(
                observations, index, rules.max_gps_gap_s
            )
            smoothed_dist = min(
                nearest.distance_m,
                geometry.project(smooth_coord).distance_m,
            )
        raw_projections.append((nearest, smoothed_dist))

    projected: list[ProjectedObservation] = []
    progress = 0.0
    tolerance = rules.route_tolerance_m
    total = len(observations)

    for index, point in enumerate(observations):
        nearest, smoothed_dist = raw_projections[index]
        is_outlier = False
        if (
            not reference
            and 0 < index < total - 1
            and nearest.distance_m > tolerance
            and raw_projections[index - 1][0].distance_m <= tolerance
            and raw_projections[index + 1][0].distance_m <= tolerance
        ):
            before = (
                point.observed_at - observations[index - 1].observed_at
            ).total_seconds()
            after = (
                observations[index + 1].observed_at - point.observed_at
            ).total_seconds()
            if max(before, after) <= rules.max_gps_gap_s:
                is_outlier = True

        if nearest.distance_m <= tolerance:
            forward = (
                nearest
                if nearest.progress_m >= progress
                else geometry.project(point.coordinates, from_progress=progress)
            )
            if forward.distance_m <= tolerance:
                progress = max(progress, forward.progress_m)
        projected.append(
            ProjectedObservation(
                observation=point,
                raw_distance_m=nearest.distance_m,
                smoothed_distance_m=smoothed_dist,
                progress_m=max(progress, nearest.progress_m),
                is_outlier=is_outlier,
            )
        )
    return projected


def _visit_progress(geometry: RouteGeometry, plan: ResolvedTripPlan) -> list[float]:
    visit_progress: list[float] = []
    progress = 0.0
    for visit in plan.visits:
        progress = geometry.project(
            visit.coordinates, from_progress=progress
        ).progress_m
        visit_progress.append(progress)
    return visit_progress


def _visit_section(
    plan: ResolvedTripPlan,
    visit_progress: list[float],
    progress_m: float,
) -> tuple[str, str]:
    position = bisect_right(visit_progress, progress_m) - 1
    position = max(0, min(position, len(visit_progress) - 2))
    from_visit_id = plan.visits[position].visit_id
    to_visit_id = plan.visits[min(position + 1, len(visit_progress) - 1)].visit_id
    return from_visit_id, to_visit_id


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
        if not reference and not confirmed and index > 0:
            gap = (
                point.observed_at - track[index - 1].observation.observed_at
            ).total_seconds()
            if gap > rules.max_gps_gap_s:
                first_outside = None
                last_inside = None
        # Smoothing filters the first sample once its successor arrives.
        # Subsequent samples use raw distances so the episode cannot disappear
        # when the newest sample gains a successor.
        effective_distance = (
            projection.raw_distance_m
            if reference or first_outside is not None
            else projection.smoothed_distance_m
        )
        outside = (
            not projection.is_outlier and effective_distance > rules.route_tolerance_m
        )
        if outside and first_outside is None:
            first_outside = index
            max_distance = projection.raw_distance_m
            confirmed = reference
        elif outside:
            confirmed = True
            max_distance = max(max_distance, projection.raw_distance_m)

        is_last = index == len(track) - 1
        if first_outside is not None and confirmed and (not outside or is_last):
            exit_point = track[first_outside].observation
            anchor = first_outside if last_inside is None else last_inside
            from_visit_id, to_visit_id = _visit_section(
                plan, visit_progress, track[anchor].progress_m
            )
            episodes.append(
                Episode(
                    event_id=uuid4().hex,
                    from_visit_id=from_visit_id,
                    to_visit_id=to_visit_id,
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
            if not projection.is_outlier:
                last_inside = index
    return tuple(episodes)


def _estimate_sample(
    geometry: RouteGeometry,
    previous: Observation,
    following: Observation,
    at: datetime,
) -> DistanceSample:
    coordinates = _interpolate_coordinates(previous, following, at)
    return DistanceSample(
        at, coordinates, geometry.project(coordinates).distance_m, "estimated"
    )


def _interpolated_gap_samples(
    geometry: RouteGeometry,
    previous: Observation,
    following: Observation,
    interval_s: float,
    cadence_s: float,
) -> list[DistanceSample]:
    missing_steps = min(_MAX_INTERPOLATED_POINTS, round(interval_s / cadence_s) - 1)
    if missing_steps <= 1:
        midpoint = (
            previous.observed_at + (following.observed_at - previous.observed_at) / 2
        )
        return [_estimate_sample(geometry, previous, following, midpoint)]
    total_delta = following.observed_at - previous.observed_at
    return [
        _estimate_sample(
            geometry,
            previous,
            following,
            previous.observed_at + total_delta * (step / (missing_steps + 1)),
        )
        for step in range(1, missing_steps + 1)
    ]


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
            gap_s = intervals[index - 1]
            if gap_s > rules.max_gps_gap_s:
                samples.append(DistanceSample(midpoint, None, None, "unconfirmed"))
            elif cadence is not None and gap_s >= 2 * cadence:
                samples.extend(
                    _interpolated_gap_samples(geometry, previous, point, gap_s, cadence)
                )
        if projection.is_outlier:
            previous = track[index - 1].observation
            following = track[index + 1].observation
            samples.append(
                _estimate_sample(geometry, previous, following, point.observed_at)
            )
            continue
        samples.append(
            DistanceSample(
                point.observed_at,
                point.coordinates,
                projection.raw_distance_m,
                "observed",
            )
        )
    return tuple(samples)


def _find_gaps(
    track: list[ProjectedObservation],
    plan: ResolvedTripPlan,
    visit_progress: list[float],
    rules: Rules,
) -> tuple[Gap, ...]:
    gaps: list[Gap] = []
    for earlier, later in pairwise(track):
        delta_s = (
            later.observation.observed_at - earlier.observation.observed_at
        ).total_seconds()
        if delta_s <= rules.max_gps_gap_s:
            continue
        from_visit_id: str | None = None
        to_visit_id: str | None = None
        if visit_progress:
            from_visit_id, _ = _visit_section(plan, visit_progress, earlier.progress_m)
            _, to_visit_id = _visit_section(plan, visit_progress, later.progress_m)
        gaps.append(
            Gap(
                from_at=earlier.observation.observed_at,
                to_at=later.observation.observed_at,
                from_visit_id=from_visit_id,
                to_visit_id=to_visit_id,
            )
        )
    return tuple(gaps)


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
    track = _project_track(geometry, observations, rules, reference=reference)
    visit_progress = _visit_progress(geometry, plan)
    return RouteResult(
        distances=() if reference else _distance_series(geometry, track, rules),
        episodes=_find_deviations(
            track, plan, visit_progress, rules, reference=reference
        ),
        gaps=() if reference else _find_gaps(track, plan, visit_progress, rules),
    )
