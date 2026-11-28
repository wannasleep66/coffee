from bisect import bisect_left, bisect_right
from datetime import datetime
from math import hypot

from app.modules.runs.domain import (
    Observation,
    Rules,
    ScheduleStatus,
    StopResult,
    VisitResult,
)
from app.modules.trip_plans.domain import (
    Coordinate,
    PlannedStopVisit,
    ResolvedTripPlan,
)
from app.modules.trip_plans.graph import haversine_distance_m

_MAX_LONGITUDE_DEG = 180.0
_MAX_LATITUDE_DEG = 90.0


def _is_valid_coordinate(coordinates: Coordinate) -> bool:
    lon, lat = coordinates
    return (
        hypot(lon, lat) < float("inf")
        and -_MAX_LONGITUDE_DEG <= lon <= _MAX_LONGITUDE_DEG
        and -_MAX_LATITUDE_DEG <= lat <= _MAX_LATITUDE_DEG
    )


def _is_single_outlier(
    observations: tuple[Observation, ...],
    index: int,
    stop_distances: dict[str, float],
    stop_coordinates: dict[str, Coordinate],
    rules: Rules,
) -> bool:
    if not (0 < index < len(observations) - 1):
        return False
    current = observations[index]
    prev_obs = observations[index - 1]
    next_obs = observations[index + 1]
    before = (current.observed_at - prev_obs.observed_at).total_seconds()
    after = (next_obs.observed_at - current.observed_at).total_seconds()
    if max(before, after) > rules.max_gps_gap_s:
        return False

    jump_from_prev = haversine_distance_m(prev_obs.coordinates, current.coordinates)
    jump_to_next = haversine_distance_m(current.coordinates, next_obs.coordinates)
    neighbor_span = haversine_distance_m(prev_obs.coordinates, next_obs.coordinates)
    threshold = max(2.0 * rules.route_tolerance_m, 3.0 * rules.stop_radius_m)

    if (
        min(jump_from_prev, jump_to_next) <= threshold
        or min(jump_from_prev, jump_to_next) <= 2.0 * neighbor_span
    ):
        return False

    # Verify that neither immediate neighbor is within the stop radius of any stop
    # that the outlier point appears to hit.
    for stop_id, dist in stop_distances.items():
        if dist <= rules.stop_radius_m:
            coords = stop_coordinates[stop_id]
            if (
                haversine_distance_m(prev_obs.coordinates, coords)
                <= rules.stop_radius_m * 2.0
                or haversine_distance_m(next_obs.coordinates, coords)
                <= rules.stop_radius_m * 2.0
            ):
                return False
    return True


def _match_visits(
    plan: ResolvedTripPlan, observations: tuple[Observation, ...], rules: Rules
) -> dict[int, datetime]:
    radius = rules.stop_radius_m
    matched: dict[int, datetime] = {}
    occupied_stops: set[str] = set()
    next_visit = 0
    deferred: tuple[int, datetime] | None = None
    stop_coordinates = {visit.stop_id: visit.coordinates for visit in plan.visits}
    for pt_index, point in enumerate(observations):
        if not _is_valid_coordinate(point.coordinates):
            continue
        distances = {
            stop_id: haversine_distance_m(point.coordinates, coordinates)
            for stop_id, coordinates in stop_coordinates.items()
        }
        if _is_single_outlier(
            observations, pt_index, distances, stop_coordinates, rules
        ):
            continue
        occupied_stops.intersection_update(
            stop_id for stop_id, distance in distances.items() if distance <= radius
        )
        candidates = (
            index
            for index, visit in enumerate(plan.visits[next_visit:], start=next_visit)
            if visit.stop_id not in occupied_stops
            and distances[visit.stop_id] <= radius
        )
        index = next(candidates, None)
        if index is None:
            continue
        visit = plan.visits[index]
        occupied_stops.add(visit.stop_id)
        previous = next_visit - 1
        is_repeat = next_visit > 0 and plan.visits[previous].stop_id == visit.stop_id
        if is_repeat and index > next_visit:
            # Wait for evidence that the track reaches an intervening stop.
            last_visit = plan.visits[previous]
            delay = matched[previous] - last_visit.planned_at
            deviation = abs((point.observed_at - visit.planned_at) - delay)
            if deferred is None or deviation < abs(
                (deferred[1] - visit.planned_at) - delay
            ):
                deferred = index, point.observed_at
            continue
        if deferred is not None and deferred[0] < index:
            # This observation follows the deferred visit in the schedule.
            matched[deferred[0]] = deferred[1]
        deferred = None
        matched[index] = point.observed_at
        next_visit = index + 1
        if next_visit == len(plan.visits):
            break
    if deferred is not None:
        matched[deferred[0]] = deferred[1]
    return matched


def _expected_time(
    plan: ResolvedTripPlan, index: int, matches: list[tuple[int, datetime]]
) -> float:
    planned = plan.visits[index].planned_at.timestamp()
    position = bisect_left(matches, index, key=lambda item: item[0])
    previous = matches[position - 1] if position else None
    following = matches[position] if position < len(matches) else None
    if previous is not None and following is not None:
        planned_from = plan.visits[previous[0]].planned_at.timestamp()
        planned_to = plan.visits[following[0]].planned_at.timestamp()
        if planned_from < planned_to:
            fraction = (planned - planned_from) / (planned_to - planned_from)
        else:
            fraction = (index - previous[0]) / (following[0] - previous[0])
        actual_from = previous[1].timestamp()
        return actual_from + fraction * (following[1].timestamp() - actual_from)
    anchor = previous or following
    if anchor is not None:
        return (
            planned
            + anchor[1].timestamp()
            - plan.visits[anchor[0]].planned_at.timestamp()
        )
    return planned


def _has_coverage(times: list[float], expected: float, max_gap: float) -> bool:
    index = bisect_left(times, expected)
    if index < len(times) and times[index] == expected:
        following = bisect_right(times, expected)
        return (index > 0 and expected - times[index - 1] <= max_gap) or (
            following < len(times) and times[following] - expected <= max_gap
        )
    return 0 < index < len(times) and times[index] - times[index - 1] <= max_gap


def _confirmed_visit(
    visit: PlannedStopVisit, observed_at: datetime, rules: Rules
) -> VisitResult:
    delta_s = (observed_at - visit.planned_at).total_seconds()
    status: ScheduleStatus = "on_time"
    if delta_s < -rules.early_tolerance_s:
        status = "early"
    elif delta_s > rules.late_tolerance_s:
        status = "late"
    return VisitResult(
        visit.visit_id,
        visit.stop_id,
        visit.planned_at,
        "confirmed",
        observed_at,
        delta_s,
        status,
    )


def pending_stops(plan: ResolvedTripPlan) -> StopResult:
    visits = tuple(
        VisitResult(visit.visit_id, visit.stop_id, visit.planned_at, "pending")
        for visit in plan.visits
    )
    return StopResult(
        visits=visits,
        confirmed_count=0,
        planned_count=len(visits),
        confirmed_fraction=0.0,
    )


def analyse_stops_live(
    plan: ResolvedTripPlan, observations: tuple[Observation, ...], rules: Rules
) -> StopResult:
    matched = _match_visits(plan, observations, rules)
    results = tuple(
        _confirmed_visit(visit, matched[index], rules)
        if index in matched
        else VisitResult(visit.visit_id, visit.stop_id, visit.planned_at, "pending")
        for index, visit in enumerate(plan.visits)
    )
    planned_count = len(results)
    confirmed_count = len(matched)
    return StopResult(
        visits=results,
        confirmed_count=confirmed_count,
        planned_count=planned_count,
        confirmed_fraction=confirmed_count / planned_count if planned_count else 0.0,
    )


def analyse_stops(
    plan: ResolvedTripPlan, observations: tuple[Observation, ...], rules: Rules
) -> StopResult:
    matched = _match_visits(plan, observations, rules)
    matches = list(matched.items())
    times = [point.observed_at.timestamp() for point in observations]
    results: list[VisitResult] = []
    for index, visit in enumerate(plan.visits):
        observed_at = matched.get(index)
        if observed_at is not None:
            results.append(_confirmed_visit(visit, observed_at, rules))
            continue
        covered = _has_coverage(
            times, _expected_time(plan, index, matches), rules.max_gps_gap_s
        )
        results.append(
            VisitResult(
                visit.visit_id,
                visit.stop_id,
                visit.planned_at,
                "missed" if covered else "unconfirmed",
            )
        )
    planned_count = len(results)
    return StopResult(
        visits=tuple(results),
        confirmed_count=len(matched),
        planned_count=planned_count,
        confirmed_fraction=len(matched) / planned_count if planned_count else 0,
    )


def analyse_reference_stops(
    plan: ResolvedTripPlan, visits: dict[str, datetime], rules: Rules
) -> StopResult:
    results = tuple(
        _confirmed_visit(visit, visits[visit.visit_id], rules)
        if visit.visit_id in visits
        else VisitResult(visit.visit_id, visit.stop_id, visit.planned_at, "missed")
        for visit in plan.visits
    )
    confirmed = sum(result.status == "confirmed" for result in results)
    return StopResult(
        results, confirmed, len(results), confirmed / len(results) if results else 0
    )
