from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from math import atan2, cos, degrees, isfinite, pi, radians, sin
from random import Random

from app.core.errors import DomainValidationError
from app.modules.simulator.domain import (
    ActualPosition,
    ActualVisit,
    AssignedTrip,
    DetourScenarioEvent,
    EarlyScenarioEvent,
    GpsLossScenarioEvent,
    GpsNoiseScenarioEvent,
    GpsOutlierScenarioEvent,
    GpsPoint,
    GroundTruth,
    LateScenarioEvent,
    MotionConfig,
    ReferenceEvent,
    ReferenceEventKind,
    ScenarioEvent,
    SimulatedTripExecution,
    SimulationAssignment,
    SimulationClock,
    SimulationRunResult,
    SimulationStart,
    SimulationStreamEvent,
    TrafficScenarioEvent,
    TripFinished,
    TripStarted,
    TripState,
)
from app.modules.trip_plans.domain import (
    Coordinate,
    DetourPath,
    LineStringGeometry,
    PlannedStopVisit,
    RoadSegment,
)
from app.modules.trip_plans.graph import (
    build_detour_path,
    haversine_distance_m,
    merge_edge_geometries,
)

EARTH_RADIUS_M = 6_371_008.8
STOP_REACH_THRESHOLD_M = 35.0
MIN_CRUISE_SPEED_MPS = 0.5
MIN_POLYLINE_POINTS = 2
MIN_TRIP_VISITS = 2
FULL_CIRCLE_DEG = 360.0
EPSILON_S = 1e-6
EPSILON_M = 1e-9
EPSILON_DENOM = 1e-15

type RawStateItem = tuple[
    float,
    datetime,
    Coordinate,
    float,
    float | None,
    float,
]


@dataclass(frozen=True)
class PolylineProfile:
    points: tuple[Coordinate, ...]
    cumulative_m: tuple[float, ...]
    total_length_m: float


@dataclass(frozen=True)
class ActiveDetourSpan:
    scenario_id: str
    detour: DetourPath
    start_dist_m: float
    end_dist_m: float
    exit_coordinates: Coordinate


@dataclass(frozen=True)
class LegSpec:
    from_visit: PlannedStopVisit
    to_visit: PlannedStopVisit
    start_dist_m: float
    end_dist_m: float
    target_duration_s: float
    dwell_after_s: float


@dataclass
class BusScenarioGroup:
    traffic: list[TrafficScenarioEvent] = field(default_factory=list)
    early_by_visit: dict[str, EarlyScenarioEvent] = field(default_factory=dict)
    late_by_visit: dict[str, LateScenarioEvent] = field(default_factory=dict)
    detours: list[DetourScenarioEvent] = field(default_factory=list)
    gps_loss: list[GpsLossScenarioEvent] = field(default_factory=list)
    gps_noise: list[GpsNoiseScenarioEvent] = field(default_factory=list)
    gps_outliers: list[GpsOutlierScenarioEvent] = field(default_factory=list)


def validate_motion_config(motion: MotionConfig) -> None:
    finite_fields = (
        motion.gps_interval_s,
        motion.max_speed_mps,
        motion.acceleration_mps2,
        motion.braking_mps2,
        motion.dwell_s,
        motion.speed_variation_mps,
        motion.gps_jitter_m,
    )
    if not all(isfinite(val) for val in finite_fields):
        code = "invalid_motion_config"
        raise DomainValidationError(code)
    if (
        motion.gps_interval_s <= 0
        or motion.max_speed_mps <= 0
        or motion.acceleration_mps2 <= 0
        or motion.braking_mps2 <= 0
        or motion.dwell_s < 0
        or motion.speed_variation_mps < 0
        or motion.gps_jitter_m < 0
    ):
        code = "invalid_motion_config"
        raise DomainValidationError(code)


def validate_assignment_consistency(assignment: SimulationAssignment) -> None:
    ex = assignment.execution
    plan = assignment.plan
    net = assignment.network

    if (
        ex.trip_id != plan.trip_id
        or ex.route_id != plan.route_id
        or ex.direction_id != plan.direction_id
        or ex.plan_version != plan.plan_version
    ):
        code = "assignment_plan_mismatch"
        raise DomainValidationError(code)

    if net.direction_id != plan.direction_id or net.plan_version != plan.plan_version:
        code = "network_plan_mismatch"
        raise DomainValidationError(code)

    for detour in assignment.detours.values():
        if (
            detour.direction_id != plan.direction_id
            or detour.plan_version != plan.plan_version
        ):
            code = "detour_plan_mismatch"
            raise DomainValidationError(code)


def build_polyline_profile(geometry: LineStringGeometry) -> PolylineProfile:
    pts = geometry.coordinates
    if len(pts) < MIN_POLYLINE_POINTS:
        code = "invalid_geometry"
        raise DomainValidationError(code)
    cumulative: list[float] = [0.0]
    for a, b in pairwise(pts):
        cumulative.append(cumulative[-1] + haversine_distance_m(a, b))
    if cumulative[-1] <= EPSILON_M:
        code = "invalid_geometry"
        raise DomainValidationError(code)
    return PolylineProfile(
        points=pts,
        cumulative_m=tuple(cumulative),
        total_length_m=cumulative[-1],
    )


def compute_bearing_deg(first: Coordinate, second: Coordinate) -> float | None:
    if first == second:
        return None
    lon1, lat1 = radians(first[0]), radians(first[1])
    lon2, lat2 = radians(second[0]), radians(second[1])
    dlon = lon2 - lon1
    y = sin(dlon) * cos(lat2)
    x = cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(dlon)
    angle = (degrees(atan2(y, x)) + FULL_CIRCLE_DEG) % FULL_CIRCLE_DEG
    rounded = round(angle, 2)
    if rounded >= FULL_CIRCLE_DEG or rounded < EPSILON_M:
        return 0.0
    return rounded


def interpolate_along_profile(
    profile: PolylineProfile,
    distance_m: float,
) -> tuple[Coordinate, float | None]:
    clamped = max(0.0, min(distance_m, profile.total_length_m))
    pts = profile.points
    cum = profile.cumulative_m

    last_valid_heading: float | None = None
    for a, b in pairwise(pts):
        candidate = compute_bearing_deg(a, b)
        if candidate is not None:
            last_valid_heading = candidate
            break

    for idx in range(len(pts) - 1):
        seg_start = cum[idx]
        seg_end = cum[idx + 1]
        seg_len = seg_end - seg_start
        a = pts[idx]
        b = pts[idx + 1]
        seg_heading = compute_bearing_deg(a, b)
        if seg_heading is not None:
            last_valid_heading = seg_heading
        if clamped <= seg_end or idx == len(pts) - 2:
            if seg_len <= EPSILON_M:
                return b, last_valid_heading
            ratio = max(0.0, min(1.0, (clamped - seg_start) / seg_len))
            lon = a[0] + (b[0] - a[0]) * ratio
            lat = a[1] + (b[1] - a[1]) * ratio
            return (round(lon, 6), round(lat, 6)), last_valid_heading

    return pts[-1], last_valid_heading


def offset_coordinates_m(
    coord: Coordinate,
    east_m: float,
    north_m: float,
) -> Coordinate:
    lon, lat = coord
    dlat = degrees(north_m / EARTH_RADIUS_M)
    cos_lat = max(0.01, cos(radians(lat)))
    dlon = degrees(east_m / (EARTH_RADIUS_M * cos_lat))
    new_lon = max(-180.0, min(180.0, round(lon + dlon, 6)))
    new_lat = max(-90.0, min(90.0, round(lat + dlat, 6)))
    return (new_lon, new_lat)


def project_point_onto_segment(
    point: Coordinate,
    seg_a: Coordinate,
    seg_b: Coordinate,
) -> tuple[float, float]:
    if seg_a == seg_b:
        return 0.0, haversine_distance_m(point, seg_a)
    cos_lat = cos(radians((seg_a[1] + seg_b[1]) / 2.0))
    ax, ay = seg_a[0] * cos_lat, seg_a[1]
    bx, by = seg_b[0] * cos_lat, seg_b[1]
    px, py = point[0] * cos_lat, point[1]
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= EPSILON_DENOM:
        return 0.0, haversine_distance_m(point, seg_a)
    ratio = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    proj: Coordinate = (
        seg_a[0] + (seg_b[0] - seg_a[0]) * ratio,
        seg_a[1] + (seg_b[1] - seg_a[1]) * ratio,
    )
    return ratio, haversine_distance_m(point, proj)


def min_distance_to_profile_m(
    point: Coordinate,
    profile: PolylineProfile,
) -> float:
    return min(
        project_point_onto_segment(point, a, b)[1] for a, b in pairwise(profile.points)
    )


def map_visits_to_profile(
    visits: tuple[PlannedStopVisit, ...],
    profile: PolylineProfile,
) -> tuple[tuple[PlannedStopVisit, float], ...]:
    mapped: list[tuple[PlannedStopVisit, float]] = []
    min_dist_along = 0.0
    pts = profile.points
    cum = profile.cumulative_m

    for idx, visit in enumerate(visits):
        if idx == 0:
            mapped.append((visit, 0.0))
            continue
        if (
            idx == len(visits) - 1
            and haversine_distance_m(visit.coordinates, pts[-1])
            <= STOP_REACH_THRESHOLD_M
        ):
            mapped.append((visit, profile.total_length_m))
            min_dist_along = profile.total_length_m
            continue

        best_along: float | None = None
        best_perp = float("inf")
        for seg_idx in range(len(pts) - 1):
            ratio, perp_m = project_point_onto_segment(
                visit.coordinates,
                pts[seg_idx],
                pts[seg_idx + 1],
            )
            seg_len = cum[seg_idx + 1] - cum[seg_idx]
            candidate_along = cum[seg_idx] + ratio * seg_len
            if candidate_along + 1e-3 < min_dist_along:
                continue
            if perp_m <= STOP_REACH_THRESHOLD_M and perp_m < best_perp:
                best_perp = perp_m
                best_along = max(min_dist_along, candidate_along)

        if best_along is not None:
            mapped.append((visit, best_along))
            min_dist_along = best_along

    return tuple(mapped)


def _make_rng(run_id: str, run_trip_id: str) -> Random:
    digest = sha256(f"{run_id}:{run_trip_id}".encode()).digest()
    seed_int = int.from_bytes(digest[:8], "big")
    return Random(seed_int)  # noqa: S311


def _resolve_active_detours(  # noqa: C901, PLR0912
    assignment: SimulationAssignment,
    detour_events: list[DetourScenarioEvent],
) -> tuple[LineStringGeometry, list[ActiveDetourSpan]]:
    if not detour_events:
        return assignment.plan.geometry, []

    plan_edges = tuple(e for e in assignment.network.edges if e.on_plan)
    edges_by_id = {e.edge_id: e for e in assignment.network.edges}

    resolved_detours: list[tuple[int, int, str, DetourPath]] = []
    plan_edge_idx = {edge.edge_id: idx for idx, edge in enumerate(plan_edges)}

    for event in detour_events:
        detour = assignment.detours.get(event.scenario_id)
        if detour is None:
            detour = build_detour_path(
                network=assignment.network,
                exit_node_id=event.exit_node_id,
                rejoin_node_id=event.rejoin_node_id,
            )
        if not detour.bypassed_edge_ids:
            code = "invalid_detour_nodes"
            raise DomainValidationError(code)
        try:
            start_idx = plan_edge_idx[detour.bypassed_edge_ids[0]]
            end_idx = plan_edge_idx[detour.bypassed_edge_ids[-1]]
        except KeyError as exc:
            code = "invalid_detour_nodes"
            raise DomainValidationError(code) from exc
        if end_idx < start_idx:
            code = "invalid_detour_nodes"
            raise DomainValidationError(code)
        resolved_detours.append((start_idx, end_idx, event.scenario_id, detour))

    resolved_detours.sort(key=lambda item: (item[0], item[1]))
    for prev_item, next_item in pairwise(resolved_detours):
        if next_item[0] <= prev_item[1]:
            code = "overlapping_detours"
            raise DomainValidationError(code)

    combined_edges: list[RoadSegment] = []
    spans: list[ActiveDetourSpan] = []
    cursor = 0
    running_dist_m = 0.0

    for start_idx, end_idx, scenario_id, detour in resolved_detours:
        for plan_edge in plan_edges[cursor:start_idx]:
            combined_edges.append(plan_edge)
            running_dist_m += build_polyline_profile(plan_edge.geometry).total_length_m

        detour_start_dist = running_dist_m
        for det_edge_id in detour.detour_edge_ids:
            det_edge = edges_by_id.get(det_edge_id)
            if det_edge is not None:
                combined_edges.append(det_edge)
                running_dist_m += build_polyline_profile(
                    det_edge.geometry
                ).total_length_m
        if running_dist_m <= detour_start_dist:
            running_dist_m = (
                detour_start_dist
                + build_polyline_profile(detour.detour_geometry).total_length_m
            )
        detour_end_dist = running_dist_m

        spans.append(
            ActiveDetourSpan(
                scenario_id=scenario_id,
                detour=detour,
                start_dist_m=detour_start_dist,
                end_dist_m=detour_end_dist,
                exit_coordinates=detour.detour_geometry.coordinates[0],
            )
        )
        cursor = end_idx + 1

    combined_edges.extend(plan_edges[cursor:])

    if len(resolved_detours) == 1:
        full_geom = resolved_detours[0][3].full_geometry
    else:
        full_geom = merge_edge_geometries(tuple(combined_edges))

    return full_geom, spans


def _compute_trapezoid_speed(
    leg: LegSpec,
    elapsed_in_leg_s: float,
    motion: MotionConfig,
    speed_factor: float,
    rng: Random,
) -> tuple[float, float]:
    leg_duration_s = leg.target_duration_s
    leg_length_m = max(0.0, leg.end_dist_m - leg.start_dist_m)
    if leg_duration_s <= EPSILON_S or leg_length_m <= EPSILON_S:
        return 1.0, 0.0

    progress_time = max(0.0, min(1.0, elapsed_in_leg_s / leg_duration_s))
    avg_speed = (leg_length_m / leg_duration_s) * speed_factor
    cruise_speed = min(
        motion.max_speed_mps * speed_factor,
        max(MIN_CRUISE_SPEED_MPS, avg_speed * 1.15),
    )

    accel_time = min(
        leg_duration_s * 0.25,
        cruise_speed / max(0.1, motion.acceleration_mps2),
    )
    brake_time = min(
        leg_duration_s * 0.25,
        cruise_speed / max(0.1, motion.braking_mps2),
    )

    if elapsed_in_leg_s < accel_time and accel_time > EPSILON_S:
        base_speed = cruise_speed * (elapsed_in_leg_s / accel_time)
    elif elapsed_in_leg_s > leg_duration_s - brake_time and brake_time > EPSILON_S:
        rem = max(0.0, leg_duration_s - elapsed_in_leg_s)
        base_speed = cruise_speed * (rem / brake_time)
    else:
        base_speed = cruise_speed

    if motion.speed_variation_mps > 0 and 0.0 < progress_time < 1.0:
        delta = rng.uniform(
            -motion.speed_variation_mps,
            motion.speed_variation_mps,
        )
        base_speed = max(
            0.2,
            min(motion.max_speed_mps * speed_factor, base_speed + delta),
        )

    smooth_progress = (
        3.0 * (progress_time**2) - 2.0 * (progress_time**3)
        if accel_time > 0 or brake_time > 0
        else progress_time
    )
    mixed_progress = 0.7 * progress_time + 0.3 * smooth_progress
    return max(0.0, min(1.0, mixed_progress)), round(max(0.0, base_speed), 2)


def _build_visit_target_times(
    reachable_visits: tuple[tuple[PlannedStopVisit, float], ...],
    early_by_visit: dict[str, EarlyScenarioEvent],
    late_by_visit: dict[str, LateScenarioEvent],
    dwell_s: float,
    max_speed_mps: float,
) -> tuple[list[datetime], dict[str, tuple[ScenarioEvent, datetime]]]:
    target_times: list[datetime] = []
    applied_shifts: dict[str, tuple[ScenarioEvent, datetime]] = {}
    cumulative_shift_s = 0.0

    for idx, (visit, dist_m) in enumerate(reachable_visits):
        if visit.visit_id in early_by_visit:
            ev = early_by_visit[visit.visit_id]
            cumulative_shift_s -= ev.advance_s
        if visit.visit_id in late_by_visit:
            ev_late = late_by_visit[visit.visit_id]
            cumulative_shift_s += ev_late.delay_s

        candidate = visit.planned_at + timedelta(seconds=cumulative_shift_s)
        if idx > 0:
            prev_dist_m = reachable_visits[idx - 1][1]
            leg_dist_m = max(0.0, dist_m - prev_dist_m)
            min_travel_s = max(
                1.0,
                leg_dist_m / max(MIN_CRUISE_SPEED_MPS, max_speed_mps),
            )
            prev_dwell_s = 0.0 if idx == 1 else dwell_s
            min_arrival = target_times[-1] + timedelta(
                seconds=prev_dwell_s + min_travel_s
            )
            candidate = max(candidate, min_arrival)

        target_times.append(candidate)
        if visit.visit_id in early_by_visit:
            applied_shifts[visit.visit_id] = (
                early_by_visit[visit.visit_id],
                candidate,
            )
        elif visit.visit_id in late_by_visit:
            applied_shifts[visit.visit_id] = (
                late_by_visit[visit.visit_id],
                candidate,
            )

    return target_times, applied_shifts


def _group_bus_scenarios(  # noqa: C901, PLR0912
    plan_visits: tuple[PlannedStopVisit, ...],
    bus_scenarios: list[ScenarioEvent],
) -> BusScenarioGroup:
    known_visit_ids = {v.visit_id for v in plan_visits}
    group = BusScenarioGroup()

    for event in bus_scenarios:
        if isinstance(event, (EarlyScenarioEvent, LateScenarioEvent)):
            if event.visit_id not in known_visit_ids:
                code = "visit_not_found"
                raise DomainValidationError(code)
            if (
                event.visit_id in group.early_by_visit
                or event.visit_id in group.late_by_visit
            ):
                code = "conflicting_visit_schedule_events"
                raise DomainValidationError(code)
            if isinstance(event, EarlyScenarioEvent):
                if event.advance_s <= 0 or not isfinite(event.advance_s):
                    code = "invalid_scenario_event"
                    raise DomainValidationError(code)
                group.early_by_visit[event.visit_id] = event
            else:
                if event.delay_s <= 0 or not isfinite(event.delay_s):
                    code = "invalid_scenario_event"
                    raise DomainValidationError(code)
                group.late_by_visit[event.visit_id] = event
        elif isinstance(event, TrafficScenarioEvent):
            if (
                event.offset_s < 0
                or event.duration_s <= 0
                or not (0.0 < event.speed_factor < 1.0)
            ):
                code = "invalid_scenario_event"
                raise DomainValidationError(code)
            group.traffic.append(event)
        elif isinstance(event, DetourScenarioEvent):
            if (event.exit_node_id is None) != (event.rejoin_node_id is None):
                code = "invalid_detour_nodes"
                raise DomainValidationError(code)
            group.detours.append(event)
        elif isinstance(event, GpsLossScenarioEvent):
            if event.offset_s < 0 or event.duration_s <= 0:
                code = "invalid_scenario_event"
                raise DomainValidationError(code)
            group.gps_loss.append(event)
        elif isinstance(event, GpsNoiseScenarioEvent):
            if event.offset_s < 0 or event.duration_s <= 0 or event.max_offset_m <= 0:
                code = "invalid_scenario_event"
                raise DomainValidationError(code)
            group.gps_noise.append(event)
        else:
            if event.offset_s < 0 or event.offset_m <= 0:
                code = "invalid_scenario_event"
                raise DomainValidationError(code)
            group.gps_outliers.append(event)

    return group


def _select_outlier_targets(
    raw_states: list[RawStateItem],
    outliers: list[GpsOutlierScenarioEvent],
    losses: list[GpsLossScenarioEvent],
) -> dict[str, int]:
    non_loss_indices = [
        idx
        for idx, state in enumerate(raw_states)
        if not any(
            loss.offset_s <= state[0] < loss.offset_s + loss.duration_s
            for loss in losses
        )
    ]
    candidate_pool = non_loss_indices or list(range(len(raw_states)))

    targets: dict[str, int] = {}
    used_indices: set[int] = set()
    for out_ev in outliers:
        in_loss = any(
            loss.offset_s <= out_ev.offset_s < loss.offset_s + loss.duration_s
            for loss in losses
        )
        if in_loss and not non_loss_indices:
            continue
        available = [i for i in candidate_pool if i not in used_indices]
        pool = available or candidate_pool
        best_idx = min(
            pool,
            key=lambda i: abs(raw_states[i][0] - out_ev.offset_s),
        )
        targets[out_ev.scenario_id] = best_idx
        used_indices.add(best_idx)
    return targets


def _estimate_detour_bounds(
    span: ActiveDetourSpan,
    raw_states: list[RawStateItem],
    actual_start: datetime,
    actual_end: datetime,
) -> tuple[datetime, datetime]:
    before_time = actual_start
    after_time = actual_end
    for _, pt_at, _, _, _, dist_m in raw_states:
        if dist_m <= span.start_dist_m:
            before_time = pt_at
        if dist_m >= span.end_dist_m:
            after_time = pt_at
            break
    return before_time, max(before_time, after_time)


def simulate_single_trip(  # noqa: PLR0915, C901, PLR0912
    assignment: SimulationAssignment,
    motion: MotionConfig,
    bus_scenarios: list[ScenarioEvent],
    stop_after_s: float | None = None,
) -> SimulatedTripExecution:
    validate_motion_config(motion)
    validate_assignment_consistency(assignment)

    execution = assignment.execution
    plan = assignment.plan
    if len(plan.visits) < MIN_TRIP_VISITS:
        code = "invalid_trip_plan"
        raise DomainValidationError(code)
    for prev_v, next_v in pairwise(plan.visits):
        if next_v.planned_at < prev_v.planned_at or next_v.position <= prev_v.position:
            code = "invalid_trip_plan"
            raise DomainValidationError(code)

    scenarios = _group_bus_scenarios(plan.visits, bus_scenarios)

    active_geometry, detour_spans = _resolve_active_detours(
        assignment, scenarios.detours
    )
    active_profile = build_polyline_profile(active_geometry)
    reachable_visits = map_visits_to_profile(plan.visits, active_profile)
    if len(reachable_visits) < MIN_TRIP_VISITS:
        code = "invalid_trip_plan"
        raise DomainValidationError(code)

    target_times, applied_shifts = _build_visit_target_times(
        reachable_visits=reachable_visits,
        early_by_visit=scenarios.early_by_visit,
        late_by_visit=scenarios.late_by_visit,
        dwell_s=motion.dwell_s,
        max_speed_mps=motion.max_speed_mps,
    )

    actual_start = target_times[0]
    legs: list[LegSpec] = []
    for idx in range(len(reachable_visits) - 1):
        v_from, d_from = reachable_visits[idx]
        v_to, d_to = reachable_visits[idx + 1]
        dep_time = target_times[idx] + timedelta(
            seconds=0.0 if idx == 0 else motion.dwell_s
        )
        arr_time = target_times[idx + 1]
        base_dur = max(1.0, (arr_time - dep_time).total_seconds())
        dwell_after = motion.dwell_s if idx + 1 < len(reachable_visits) - 1 else 0.0
        legs.append(
            LegSpec(
                from_visit=v_from,
                to_visit=v_to,
                start_dist_m=d_from,
                end_dist_m=d_to,
                target_duration_s=base_dur,
                dwell_after_s=dwell_after,
            )
        )

    rng = _make_rng(execution.run_id, execution.run_trip_id)
    interval_s = motion.gps_interval_s

    leg_idx = 0
    elapsed_in_leg_s = 0.0
    dwell_remaining_s = 0.0
    in_dwell = False
    offset_s = 0.0

    visit_actual_times: dict[str, datetime] = {
        reachable_visits[0][0].visit_id: actual_start
    }
    actual_positions: list[ActualPosition] = []
    raw_states: list[RawStateItem] = []

    detour_time_bounds: dict[str, list[datetime]] = {}
    max_total_s = max(
        7200.0,
        sum(leg.target_duration_s + leg.dwell_after_s for leg in legs) * 6.0,
    )

    while True:
        current_at = actual_start + timedelta(seconds=offset_s)
        traffic_factor = 1.0
        for tr in scenarios.traffic:
            if tr.offset_s <= offset_s < tr.offset_s + tr.duration_s:
                traffic_factor = min(traffic_factor, tr.speed_factor)

        current_leg = legs[leg_idx]
        leg_len_m = max(0.0, current_leg.end_dist_m - current_leg.start_dist_m)

        if in_dwell:
            dist_along_m = current_leg.end_dist_m
            coord = current_leg.to_visit.coordinates
            _, heading = interpolate_along_profile(active_profile, dist_along_m)
            speed_mps = 0.0
        else:
            frac, speed_mps = _compute_trapezoid_speed(
                leg=current_leg,
                elapsed_in_leg_s=elapsed_in_leg_s,
                motion=motion,
                speed_factor=traffic_factor,
                rng=rng,
            )
            dist_along_m = current_leg.start_dist_m + frac * leg_len_m
            if offset_s == 0.0:
                coord = reachable_visits[0][0].coordinates
                _, heading = interpolate_along_profile(active_profile, 0.0)
            elif frac >= 1.0 - EPSILON_S:
                coord = current_leg.to_visit.coordinates
                _, heading = interpolate_along_profile(
                    active_profile, current_leg.end_dist_m
                )
            else:
                coord, heading = interpolate_along_profile(active_profile, dist_along_m)

        actual_positions.append(ActualPosition(at=current_at, coordinates=coord))
        raw_states.append(
            (offset_s, current_at, coord, speed_mps, heading, dist_along_m)
        )

        for span in detour_spans:
            if span.start_dist_m <= dist_along_m <= span.end_dist_m:
                bounds = detour_time_bounds.setdefault(span.scenario_id, [])
                if not bounds:
                    bounds.extend([current_at, current_at])
                else:
                    bounds[1] = current_at

        if (
            stop_after_s is not None
            and offset_s + interval_s > stop_after_s + EPSILON_M
        ):
            break

        if leg_idx == len(legs) - 1 and (
            in_dwell or elapsed_in_leg_s >= current_leg.target_duration_s - EPSILON_M
        ):
            visit_actual_times.setdefault(current_leg.to_visit.visit_id, current_at)
            break

        if offset_s >= max_total_s:
            break

        step_s = interval_s
        offset_s = round(offset_s + step_s, 6)

        if in_dwell:
            dwell_remaining_s -= step_s
            if dwell_remaining_s <= EPSILON_M:
                in_dwell = False
                leg_idx += 1
                elapsed_in_leg_s = 0.0
        else:
            effective_step = step_s * traffic_factor
            rem_time_s = effective_step
            while rem_time_s > EPSILON_M:
                cur_leg = legs[leg_idx]
                needed_in_leg_s = max(0.0, cur_leg.target_duration_s - elapsed_in_leg_s)
                if rem_time_s < needed_in_leg_s - EPSILON_M:
                    elapsed_in_leg_s += rem_time_s
                    rem_time_s = 0.0
                else:
                    rem_time_s -= needed_in_leg_s
                    elapsed_in_leg_s = cur_leg.target_duration_s
                    arr_offset_s = max(
                        0.0,
                        offset_s - (rem_time_s / max(EPSILON_S, traffic_factor)),
                    )
                    arr_at = actual_start + timedelta(seconds=round(arr_offset_s, 6))
                    visit_actual_times.setdefault(cur_leg.to_visit.visit_id, arr_at)
                    if leg_idx == len(legs) - 1:
                        rem_time_s = 0.0
                        break
                    if cur_leg.dwell_after_s > 0:
                        real_rem_s = rem_time_s / max(EPSILON_S, traffic_factor)
                        if real_rem_s < cur_leg.dwell_after_s - EPSILON_M:
                            in_dwell = True
                            dwell_remaining_s = cur_leg.dwell_after_s - real_rem_s
                            rem_time_s = 0.0
                        else:
                            real_rem_s -= cur_leg.dwell_after_s
                            rem_time_s = real_rem_s * traffic_factor
                            leg_idx += 1
                            elapsed_in_leg_s = 0.0
                    else:
                        leg_idx += 1
                        elapsed_in_leg_s = 0.0

    is_interrupted = (
        stop_after_s is not None and plan.visits[-1].visit_id not in visit_actual_times
    )

    outlier_target_idx = _select_outlier_targets(
        raw_states=raw_states,
        outliers=scenarios.gps_outliers,
        losses=scenarios.gps_loss,
    )

    gps_points = _generate_gps_observations(
        execution=execution,
        raw_states=raw_states,
        motion=motion,
        scenarios=scenarios,
        outlier_target_idx=outlier_target_idx,
        rng=rng,
    )

    actual_visits = tuple(
        ActualVisit(
            visit_id=v.visit_id,
            actual_at=visit_actual_times.get(v.visit_id),
        )
        for v in plan.visits
    )

    actual_end = raw_states[-1][1]
    reference_events = _build_reference_events(
        execution=execution,
        plan_visits=plan.visits,
        visit_actual_times=visit_actual_times,
        actual_start=actual_start,
        actual_end=actual_end,
        raw_states=raw_states,
        applied_shifts=applied_shifts,
        scenarios=scenarios,
        detour_spans=detour_spans,
        detour_time_bounds=detour_time_bounds,
        outlier_target_idx=outlier_target_idx,
        is_interrupted=is_interrupted,
    )

    ground_truth = GroundTruth(
        run_id=execution.run_id,
        run_trip_id=execution.run_trip_id,
        actual_start=actual_start,
        actual_end=actual_end,
        path=tuple(actual_positions),
        visits=actual_visits,
        events=reference_events,
    )

    final_state: TripState = "interrupted" if is_interrupted else "completed"
    updated_execution = AssignedTrip(
        run_id=execution.run_id,
        run_trip_id=execution.run_trip_id,
        bus_id=execution.bus_id,
        trip_id=execution.trip_id,
        route_id=execution.route_id,
        direction_id=execution.direction_id,
        plan_version=execution.plan_version,
        state=final_state,
    )
    started = TripStarted(
        run_id=execution.run_id,
        run_trip_id=execution.run_trip_id,
        actual_start=actual_start,
    )
    finished = (
        None
        if is_interrupted
        else TripFinished(
            run_id=execution.run_id,
            run_trip_id=execution.run_trip_id,
            finished_at=actual_end,
            last_seq=len(gps_points),
        )
    )

    return SimulatedTripExecution(
        execution=updated_execution,
        started=started,
        gps_points=gps_points,
        ground_truth=ground_truth,
        finished=finished,
    )


def _generate_gps_observations(  # noqa: PLR0913
    *,
    execution: AssignedTrip,
    raw_states: list[RawStateItem],
    motion: MotionConfig,
    scenarios: BusScenarioGroup,
    outlier_target_idx: dict[str, int],
    rng: Random,
) -> tuple[GpsPoint, ...]:
    gps_points: list[GpsPoint] = []
    seq = 0
    for idx, (pt_offset_s, pt_at, true_coord, speed_mps, heading, _) in enumerate(
        raw_states
    ):
        in_loss = any(
            loss.offset_s <= pt_offset_s < loss.offset_s + loss.duration_s
            for loss in scenarios.gps_loss
        )
        if in_loss:
            continue

        obs_coord = true_coord
        if motion.gps_jitter_m > 0:
            angle = rng.uniform(0.0, 2.0 * pi)
            radius = rng.uniform(0.0, motion.gps_jitter_m)
            obs_coord = offset_coordinates_m(
                obs_coord,
                east_m=radius * cos(angle),
                north_m=radius * sin(angle),
            )

        for noise_ev in scenarios.gps_noise:
            if (
                noise_ev.offset_s
                <= pt_offset_s
                < noise_ev.offset_s + noise_ev.duration_s
            ):
                angle = rng.uniform(0.0, 2.0 * pi)
                radius = rng.uniform(
                    0.35 * noise_ev.max_offset_m,
                    noise_ev.max_offset_m,
                )
                obs_coord = offset_coordinates_m(
                    obs_coord,
                    east_m=radius * cos(angle),
                    north_m=radius * sin(angle),
                )

        for out_ev in scenarios.gps_outliers:
            if outlier_target_idx.get(out_ev.scenario_id) == idx:
                bearing_rad = radians((heading or 0.0) + 90.0)
                obs_coord = offset_coordinates_m(
                    obs_coord,
                    east_m=out_ev.offset_m * sin(bearing_rad),
                    north_m=out_ev.offset_m * cos(bearing_rad),
                )

        seq += 1
        gps_points.append(
            GpsPoint(
                run_id=execution.run_id,
                run_trip_id=execution.run_trip_id,
                bus_id=execution.bus_id,
                seq=seq,
                observed_at=pt_at,
                coordinates=obs_coord,
                speed_mps=speed_mps,
                heading_deg=heading,
            )
        )
    return tuple(gps_points)


def _coord_at_offset(
    raw_states: list[RawStateItem],
    offset_s: float,
) -> Coordinate:
    closest = min(raw_states, key=lambda item: abs(item[0] - offset_s))
    return closest[2]


def _make_reference_event(  # noqa: PLR0913
    *,
    execution: AssignedTrip,
    event_id: str,
    scenario_id: str | None,
    kind: ReferenceEventKind,
    started_at: datetime,
    ended_at: datetime | None,
    coordinates: Coordinate,
    visit_id: str | None = None,
) -> ReferenceEvent:
    return ReferenceEvent(
        run_id=execution.run_id,
        run_trip_id=execution.run_trip_id,
        bus_id=execution.bus_id,
        trip_id=execution.trip_id,
        route_id=execution.route_id,
        direction_id=execution.direction_id,
        plan_version=execution.plan_version,
        event_id=event_id,
        scenario_id=scenario_id,
        kind=kind,
        started_at=started_at,
        ended_at=ended_at,
        coordinates=coordinates,
        visit_id=visit_id,
    )


def _build_reference_events(  # noqa: PLR0913, C901, PLR0912
    *,
    execution: AssignedTrip,
    plan_visits: tuple[PlannedStopVisit, ...],
    visit_actual_times: dict[str, datetime],
    actual_start: datetime,
    actual_end: datetime,
    raw_states: list[RawStateItem],
    applied_shifts: dict[str, tuple[ScenarioEvent, datetime]],
    scenarios: BusScenarioGroup,
    detour_spans: list[ActiveDetourSpan],
    detour_time_bounds: dict[str, list[datetime]],
    outlier_target_idx: dict[str, int],
    is_interrupted: bool,
) -> tuple[ReferenceEvent, ...]:
    events: list[ReferenceEvent] = []
    counter = 0

    def next_event_id() -> str:
        nonlocal counter
        counter += 1
        return f"ref_{execution.run_trip_id}_{counter}"

    total_elapsed_s = (actual_end - actual_start).total_seconds()

    window_events: tuple[
        TrafficScenarioEvent | GpsLossScenarioEvent | GpsNoiseScenarioEvent,
        ...,
    ] = (
        *scenarios.traffic,
        *scenarios.gps_loss,
        *scenarios.gps_noise,
    )
    for window_ev in window_events:
        if window_ev.offset_s > total_elapsed_s:
            continue
        st = actual_start + timedelta(seconds=window_ev.offset_s)
        en = min(actual_end, st + timedelta(seconds=window_ev.duration_s))
        events.append(
            _make_reference_event(
                execution=execution,
                event_id=next_event_id(),
                scenario_id=window_ev.scenario_id,
                kind=window_ev.kind,
                started_at=st,
                ended_at=en,
                coordinates=_coord_at_offset(raw_states, window_ev.offset_s),
            )
        )

    for visit in plan_visits:
        if visit.visit_id in applied_shifts and visit.visit_id in visit_actual_times:
            shift_ev, _ = applied_shifts[visit.visit_id]
            act_time = visit_actual_times[visit.visit_id]
            events.append(
                _make_reference_event(
                    execution=execution,
                    event_id=next_event_id(),
                    scenario_id=shift_ev.scenario_id,
                    kind=shift_ev.kind,
                    started_at=act_time,
                    ended_at=act_time,
                    coordinates=visit.coordinates,
                    visit_id=visit.visit_id,
                )
            )

    for span in detour_spans:
        bounds = detour_time_bounds.get(span.scenario_id)
        if bounds:
            st, en = bounds[0], bounds[1]
        else:
            st, en = _estimate_detour_bounds(
                span=span,
                raw_states=raw_states,
                actual_start=actual_start,
                actual_end=actual_end,
            )
        events.append(
            _make_reference_event(
                execution=execution,
                event_id=next_event_id(),
                scenario_id=span.scenario_id,
                kind="detour",
                started_at=st,
                ended_at=en,
                coordinates=span.exit_coordinates,
            )
        )

    for out_ev in scenarios.gps_outliers:
        if out_ev.offset_s > total_elapsed_s:
            continue
        target_idx = outlier_target_idx.get(out_ev.scenario_id)
        if target_idx is not None:
            _, pt_at, true_coord, _, _, _ = raw_states[target_idx]
            events.append(
                _make_reference_event(
                    execution=execution,
                    event_id=next_event_id(),
                    scenario_id=out_ev.scenario_id,
                    kind="gps_outlier",
                    started_at=pt_at,
                    ended_at=pt_at,
                    coordinates=true_coord,
                )
            )

    if not is_interrupted:
        for visit in plan_visits:
            if visit.visit_id not in visit_actual_times:
                missed_time = min(max(visit.planned_at, actual_start), actual_end)
                responsible_sc_id = _find_responsible_detour_id(
                    visit=visit,
                    detour_spans=detour_spans,
                )
                events.append(
                    _make_reference_event(
                        execution=execution,
                        event_id=next_event_id(),
                        scenario_id=responsible_sc_id,
                        kind="missed_stop",
                        started_at=missed_time,
                        ended_at=missed_time,
                        coordinates=visit.coordinates,
                        visit_id=visit.visit_id,
                    )
                )

    events.sort(key=lambda e: (e.started_at, e.event_id))
    return tuple(events)


def _find_responsible_detour_id(
    visit: PlannedStopVisit,
    detour_spans: list[ActiveDetourSpan],
) -> str | None:
    if not detour_spans:
        return None
    best_span = min(
        detour_spans,
        key=lambda sp: haversine_distance_m(
            visit.coordinates,
            sp.exit_coordinates,
        ),
    )
    return best_span.scenario_id


def simulate_run(  # noqa: C901, PLR0912, PLR0915
    start: SimulationStart,
    stop_after_s: float | None = None,
) -> SimulationRunResult:
    if not start.run_id.strip():
        code = "invalid_run_id"
        raise DomainValidationError(code)
    if stop_after_s is not None and (stop_after_s < 0 or not isfinite(stop_after_s)):
        code = "invalid_stop_offset"
        raise DomainValidationError(code)
    if not start.assignments:
        code = "empty_assignments"
        raise DomainValidationError(code)

    validate_motion_config(start.motion)

    seen_bus_ids: set[str] = set()
    seen_run_trip_ids: set[str] = set()
    for item in start.assignments:
        if item.execution.run_id != start.run_id:
            code = "run_id_mismatch"
            raise DomainValidationError(code)
        validate_assignment_consistency(item)

        bus_id = item.execution.bus_id
        if bus_id in seen_bus_ids:
            code = "duplicate_bus_assignment"
            raise DomainValidationError(code)
        seen_bus_ids.add(bus_id)

        run_trip_id = item.execution.run_trip_id
        if run_trip_id in seen_run_trip_ids:
            code = "duplicate_run_trip_id"
            raise DomainValidationError(code)
        seen_run_trip_ids.add(run_trip_id)

    seen_scenario_ids: set[str] = set()
    scenarios_by_bus: dict[str, list[ScenarioEvent]] = {b: [] for b in seen_bus_ids}
    for sc in start.scenario:
        if sc.scenario_id in seen_scenario_ids:
            code = "duplicate_scenario_id"
            raise DomainValidationError(code)
        seen_scenario_ids.add(sc.scenario_id)
        if sc.bus_id not in scenarios_by_bus:
            code = "scenario_bus_not_assigned"
            raise DomainValidationError(code)
        scenarios_by_bus[sc.bus_id].append(sc)

    full_trips = [
        simulate_single_trip(
            assignment=assignment,
            motion=start.motion,
            bus_scenarios=scenarios_by_bus[assignment.execution.bus_id],
            stop_after_s=None,
        )
        for assignment in start.assignments
    ]

    global_start = min(t.started.actual_start for t in full_trips)
    global_cutoff = (
        global_start + timedelta(seconds=stop_after_s)
        if stop_after_s is not None
        else None
    )

    simulated_trips: list[SimulatedTripExecution] = []
    clock_timestamps: set[datetime] = set()

    for assignment, full_trip in zip(start.assignments, full_trips, strict=True):
        if global_cutoff is None:
            trip_exec = full_trip
        else:
            rel_stop_s = (
                global_cutoff - full_trip.started.actual_start
            ).total_seconds()
            if rel_stop_s < 0:
                scheduled_exec = AssignedTrip(
                    run_id=assignment.execution.run_id,
                    run_trip_id=assignment.execution.run_trip_id,
                    bus_id=assignment.execution.bus_id,
                    trip_id=assignment.execution.trip_id,
                    route_id=assignment.execution.route_id,
                    direction_id=assignment.execution.direction_id,
                    plan_version=assignment.execution.plan_version,
                    state="interrupted",
                )
                empty_visits = tuple(
                    ActualVisit(visit_id=v.visit_id, actual_at=None)
                    for v in assignment.plan.visits
                )
                gt = GroundTruth(
                    run_id=assignment.execution.run_id,
                    run_trip_id=assignment.execution.run_trip_id,
                    actual_start=full_trip.started.actual_start,
                    actual_end=full_trip.started.actual_start,
                    path=(
                        ActualPosition(
                            at=full_trip.started.actual_start,
                            coordinates=assignment.plan.visits[0].coordinates,
                        ),
                    ),
                    visits=empty_visits,
                    events=(),
                )
                trip_exec = SimulatedTripExecution(
                    execution=scheduled_exec,
                    started=full_trip.started,
                    gps_points=(),
                    ground_truth=gt,
                    finished=None,
                )
            else:
                trip_exec = simulate_single_trip(
                    assignment=assignment,
                    motion=start.motion,
                    bus_scenarios=scenarios_by_bus[assignment.execution.bus_id],
                    stop_after_s=rel_stop_s,
                )

        simulated_trips.append(trip_exec)
        for pos in trip_exec.ground_truth.path:
            if global_cutoff is None or pos.at <= global_cutoff:
                clock_timestamps.add(pos.at)

    if not clock_timestamps:
        clock_timestamps.add(global_start)

    sorted_clocks = tuple(
        SimulationClock(run_id=start.run_id, simulation_at=ts)
        for ts in sorted(clock_timestamps)
    )
    any_interrupted = any(t.execution.state == "interrupted" for t in simulated_trips)
    run_state = "stopped" if any_interrupted else "completed"

    return SimulationRunResult(
        run_id=start.run_id,
        state="stopped" if run_state == "stopped" else "completed",
        clocks=sorted_clocks,
        trips=tuple(simulated_trips),
    )


def build_simulation_event_stream(
    result: SimulationRunResult,
) -> tuple[SimulationStreamEvent, ...]:
    started_at_by_time: dict[datetime, list[TripStarted]] = {}
    points_by_time: dict[datetime, list[GpsPoint]] = {}
    finished_by_time: dict[datetime, list[tuple[GroundTruth, TripFinished]]] = {}

    for trip in result.trips:
        started_at_by_time.setdefault(trip.started.actual_start, []).append(
            trip.started
        )
        for pt in trip.gps_points:
            points_by_time.setdefault(pt.observed_at, []).append(pt)
        if trip.finished is not None:
            finished_by_time.setdefault(trip.finished.finished_at, []).append(
                (trip.ground_truth, trip.finished)
            )

    stream: list[SimulationStreamEvent] = []
    for clock in result.clocks:
        ts = clock.simulation_at
        stream.append(clock)
        started_batch = sorted(
            started_at_by_time.get(ts, []),
            key=lambda s: s.run_trip_id,
        )
        stream.extend(started_batch)
        points_batch = sorted(
            points_by_time.get(ts, []),
            key=lambda p: (p.run_trip_id, p.seq),
        )
        stream.extend(points_batch)
        for gt, fin in sorted(
            finished_by_time.get(ts, []),
            key=lambda pair: pair[1].run_trip_id,
        ):
            stream.extend((gt, fin))

    return tuple(stream)
