import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.db.seeds.trip_plans import build_urban_catalog
from app.di import make_container
from app.modules.stop_control.control import (
    analyse_reference_stops,
    analyse_stops,
    analyse_stops_live,
    pending_stops,
)
from app.modules.stop_control.domain import (
    ControlStart,
    GpsPoint,
    Observation,
    PlannedStopVisit,
    ResolvedTripPlan,
    Rules,
    StopControlFinished,
    TripFinished,
    VisitUpdate,
)
from app.modules.stop_control.schemas import (
    ControlStartSchema,
    GpsPointSchema,
    StopControlFinishedSchema,
    TripFinishedSchema,
    VisitUpdateSchema,
    to_domain_control_start,
    to_domain_gps_point,
    to_domain_trip_finished,
)
from app.modules.stop_control.service import StopControlService
from app.modules.trip_plans.domain import LineStringGeometry, StopPoint
from app.modules.trip_plans.graph import haversine_distance_m

TZ = ZoneInfo("Asia/Yekaterinburg")


def _build_loop_plan(
    direction_id: str = "d7-loop",
    trip_id: str = "t101",
) -> ResolvedTripPlan:
    catalog = build_urban_catalog()
    direction = next(d for d in catalog.directions if d.direction_id == direction_id)
    trip = next(t for t in catalog.trips if t.trip_id == trip_id)
    stops_by_id = {s.stop_id: s for s in catalog.stops}

    unique_stops: list[StopPoint] = []
    seen_stops: set[str] = set()
    for v in direction.visits:
        if v.stop_id not in seen_stops:
            seen_stops.add(v.stop_id)
            unique_stops.append(stops_by_id[v.stop_id])

    schedule_by_visit = {item.visit_id: item for item in trip.schedule}
    planned_visits = tuple(
        PlannedStopVisit(
            position=pos,
            visit_id=v.visit_id,
            stop_id=v.stop_id,
            stop_name=stops_by_id[v.stop_id].name,
            coordinates=stops_by_id[v.stop_id].coordinates,
            event=schedule_by_visit[v.visit_id].event,
            planned_at=schedule_by_visit[v.visit_id].planned_at,
            source=schedule_by_visit[v.visit_id].source,
        )
        for pos, v in enumerate(direction.visits, start=1)
    )
    return ResolvedTripPlan(
        trip_id=trip.trip_id,
        route_id=direction.route_id,
        direction_id=direction.direction_id,
        plan_version=direction.plan_version,
        timezone=direction.timezone,
        departure_at=trip.departure_at,
        geometry=direction.geometry,
        stops=tuple(unique_stops),
        visits=planned_visits,
    )


def _default_rules(
    *,
    stop_radius_m: float = 25.0,
    max_gps_gap_s: float = 30.0,
    early_tolerance_s: float = 60.0,
    late_tolerance_s: float = 120.0,
) -> Rules:
    return Rules(
        route_tolerance_m=50.0,
        stop_radius_m=stop_radius_m,
        max_gps_gap_s=max_gps_gap_s,
        early_tolerance_s=early_tolerance_s,
        late_tolerance_s=late_tolerance_s,
        min_confirmed_fraction=1.0,
        fail_on_deviation=True,
        fail_on_schedule_violation=True,
        match_tolerance_s=15.0,
    )


def _obs(
    at: datetime,
    coordinates: tuple[float, float],
    speed_mps: float = 4.0,
) -> Observation:
    return Observation(
        observed_at=at,
        coordinates=coordinates,
        speed_mps=speed_mps,
        heading_deg=90.0,
    )


def test_m5_f07_distinguishes_confirmed_missed_and_unconfirmed_with_fraction() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0, max_gps_gap_s=30.0)
    v_start, v_stroitel, _v_square, v_univ, v_finish = plan.visits
    away_coord = (65.500, 57.100)

    points: list[Observation] = [
        # 1. Start confirmed on time
        _obs(v_start.planned_at, v_start.coordinates),
    ]
    # 2. Stroitel bypassed with dense 15s coverage around expected time -> missed
    points.extend(
        _obs(v_stroitel.planned_at + timedelta(seconds=offset), away_coord)
        for offset in range(-15, 76, 15)
    )
    # 3. Large GPS gap over Square -> unconfirmed
    # 4. University confirmed late (+150s > 120s tolerance)
    points.append(_obs(v_univ.planned_at + timedelta(seconds=150), v_univ.coordinates))
    # 5. Finish confirmed early (-75s < -60s tolerance)
    points.append(
        _obs(v_finish.planned_at - timedelta(seconds=75), v_finish.coordinates)
    )

    result = analyse_stops(plan, tuple(points), rules)
    assert result.planned_count == 5
    assert result.confirmed_count == 3
    assert result.confirmed_fraction == pytest.approx(3 / 5)

    statuses = [v.status for v in result.visits]
    assert statuses == ["confirmed", "missed", "unconfirmed", "confirmed", "confirmed"]

    assert result.visits[0].schedule_status == "on_time"
    assert result.visits[0].delta_s == 0.0

    assert result.visits[1].observed_at is None
    assert result.visits[1].delta_s is None
    assert result.visits[1].schedule_status is None

    assert result.visits[2].observed_at is None
    assert result.visits[2].delta_s is None
    assert result.visits[2].schedule_status is None

    assert result.visits[3].schedule_status == "late"
    assert result.visits[3].delta_s == 150.0

    assert result.visits[4].schedule_status == "early"
    assert result.visits[4].delta_s == -75.0


def test_m5_f07_schedule_tolerance_exact_boundaries_and_zero_tolerances() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(early_tolerance_s=60.0, late_tolerance_s=120.0)
    v0, v1, v2, v3, v4 = plan.visits

    observations = (
        # Exact lower boundary: -60.0s -> on_time
        _obs(v0.planned_at - timedelta(seconds=60), v0.coordinates),
        # Strictly below lower boundary: -60.001s -> early
        _obs(v1.planned_at - timedelta(seconds=60, milliseconds=1), v1.coordinates),
        # Exact upper boundary: +120.0s -> on_time
        _obs(v2.planned_at + timedelta(seconds=120), v2.coordinates),
        # Strictly above upper boundary: +120.001s -> late
        _obs(v3.planned_at + timedelta(seconds=120, milliseconds=1), v3.coordinates),
        # Exact planned time: 0.0s -> on_time
        _obs(v4.planned_at, v4.coordinates),
    )

    result = analyse_stops(plan, observations, rules)
    assert [v.schedule_status for v in result.visits] == [
        "on_time",
        "early",
        "on_time",
        "late",
        "on_time",
    ]
    assert result.visits[0].delta_s == -60.0
    assert result.visits[1].delta_s == pytest.approx(-60.001)
    assert result.visits[2].delta_s == 120.0
    assert result.visits[3].delta_s == pytest.approx(120.001)
    assert result.visits[4].delta_s == 0.0

    # Zero tolerances: only delta_s == 0.0 is on_time
    strict_rules = _default_rules(early_tolerance_s=0.0, late_tolerance_s=0.0)
    strict_obs = (
        _obs(v0.planned_at, v0.coordinates),
        _obs(v1.planned_at - timedelta(microseconds=1), v1.coordinates),
        _obs(v2.planned_at + timedelta(microseconds=1), v2.coordinates),
    )
    strict_res = analyse_stops(plan, strict_obs, strict_rules)
    assert [v.schedule_status for v in strict_res.visits[:3]] == [
        "on_time",
        "early",
        "late",
    ]


def test_m5_f07_stop_radius_boundary_and_dwell_keeps_first_entry_timestamp() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0)
    v0, v1, *_ = plan.visits
    lon0, lat0 = v0.coordinates

    # Offset ~24.5m North (inside 25m radius) and ~26.5m North (outside 25m radius)
    inside_coord = (lon0, lat0 + 0.00022)
    outside_coord = (lon0, lat0 + 0.00024)
    assert haversine_distance_m(v0.coordinates, inside_coord) <= 25.0
    assert haversine_distance_m(v0.coordinates, outside_coord) > 25.0

    t0 = v0.planned_at
    # Bus approaches outside radius, enters radius, dwells, then moves to v1
    observations = (
        _obs(t0 - timedelta(seconds=10), outside_coord),
        _obs(t0, inside_coord, speed_mps=0.0),
        _obs(t0 + timedelta(seconds=5), v0.coordinates, speed_mps=0.0),
        _obs(t0 + timedelta(seconds=10), v0.coordinates, speed_mps=0.0),
        _obs(v1.planned_at, v1.coordinates, speed_mps=0.0),
    )
    result = analyse_stops(plan, observations, rules)
    assert result.visits[0].status == "confirmed"
    # First point entering stop radius is recorded; dwell points do not overwrite it
    assert result.visits[0].observed_at == t0
    assert result.visits[0].delta_s == 0.0
    assert result.visits[1].status == "confirmed"
    assert result.visits[1].observed_at == v1.planned_at


def test_m5_f07_repeated_stop_visits_on_loop_and_multi_loop_routes() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0, max_gps_gap_s=30.0)
    v_start, v_stroitel, _v_square, _v_univ, v_finish = plan.visits

    # Case 1: Bus dwells at initial station and never leaves -> only v7-start confirmed,
    # v7-finish is not falsely confirmed by the same station occupancy.
    dwell_only = (
        _obs(v_start.planned_at, v_start.coordinates),
        _obs(v_start.planned_at + timedelta(seconds=10), v_start.coordinates),
        _obs(v_finish.planned_at, v_start.coordinates),
    )
    res_dwell = analyse_stops(plan, dwell_only, rules)
    assert res_dwell.visits[0].status == "confirmed"
    assert res_dwell.visits[-1].status == "unconfirmed"

    # Case 2: Bus leaves initial station, visits Stroitel, then returns for v7-finish
    # while skipping Square and University during a GPS blackout.
    loop_with_intervening = (
        _obs(v_start.planned_at, v_start.coordinates),
        _obs(v_stroitel.planned_at, v_stroitel.coordinates),
        _obs(v_finish.planned_at + timedelta(seconds=30), v_finish.coordinates),
    )
    res_loop = analyse_stops(plan, loop_with_intervening, rules)
    assert res_loop.visits[0].status == "confirmed"
    assert res_loop.visits[0].observed_at == v_start.planned_at
    assert res_loop.visits[1].status == "confirmed"
    assert res_loop.visits[2].status == "unconfirmed"
    assert res_loop.visits[3].status == "unconfirmed"
    assert res_loop.visits[4].status == "confirmed"
    assert res_loop.visits[4].observed_at == v_finish.planned_at + timedelta(seconds=30)
    assert res_loop.visits[4].delta_s == 30.0

    # Case 3: Deferred repeat visit when all intermediate stops had GPS loss,
    # bus left station and later returned twice (picks closest to expected delay).
    away = (65.538210, 57.150890)
    deferred_return = (
        _obs(v_start.planned_at, v_start.coordinates),
        _obs(v_start.planned_at + timedelta(seconds=120), away),
        _obs(v_finish.planned_at - timedelta(seconds=300), v_finish.coordinates),
        _obs(v_finish.planned_at - timedelta(seconds=180), away),
        _obs(v_finish.planned_at - timedelta(seconds=10), v_finish.coordinates),
    )
    res_deferred = analyse_stops(plan, deferred_return, rules)
    assert res_deferred.visits[0].status == "confirmed"
    assert res_deferred.visits[-1].status == "confirmed"
    # Second return (-10s) is closer to initial delay (0s) than first return (-300s)
    assert res_deferred.visits[-1].observed_at == v_finish.planned_at - timedelta(
        seconds=10
    )


def test_m5_anomaly_single_gps_outlier_jumping_onto_stop_does_not_confirm_it() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0, max_gps_gap_s=30.0)
    v_start, _v_stroitel, v_square, _v_univ, _v_finish = plan.visits
    t0 = v_start.planned_at

    # Bus is near start, has a single 1-tick GPS outlier jumping right onto v_square,
    # and immediately returns to near start on the next 5s tick.
    c0 = v_start.coordinates
    c_near = (c0[0] + 0.0001, c0[1])
    observations = (
        _obs(t0, c0),
        _obs(t0 + timedelta(seconds=5), c_near),
        # Outlier jumping ~800m onto v_square for a single sample
        _obs(t0 + timedelta(seconds=10), v_square.coordinates),
        _obs(t0 + timedelta(seconds=15), c_near),
        _obs(t0 + timedelta(seconds=20), c0),
    )

    result = analyse_stops(plan, observations, rules)
    assert result.visits[0].status == "confirmed"
    # v_square and v_finish must NOT be confirmed by the single-point GPS spike
    assert result.visits[2].status == "unconfirmed"
    assert result.visits[4].status == "unconfirmed"
    assert result.confirmed_count == 1


def test_m5_edge_cases_empty_plan_empty_track_and_equal_planned_times() -> None:
    base_plan = _build_loop_plan()
    rules = _default_rules(max_gps_gap_s=30.0)

    # 1. Plan with 0 visits -> confirmed_fraction = 0, no ZeroDivisionError
    empty_plan = replace(base_plan, visits=())
    empty_res = analyse_stops(empty_plan, (), rules)
    assert empty_res.visits == ()
    assert empty_res.planned_count == 0
    assert empty_res.confirmed_count == 0
    assert empty_res.confirmed_fraction == 0.0

    empty_ref = analyse_reference_stops(empty_plan, {}, rules)
    assert empty_ref.confirmed_fraction == 0.0

    # 2. Non-empty plan with 0 GPS observations (total GPS loss) -> all unconfirmed
    blind_res = analyse_stops(base_plan, (), rules)
    assert blind_res.planned_count == 5
    assert blind_res.confirmed_count == 0
    assert blind_res.confirmed_fraction == 0.0
    assert all(v.status == "unconfirmed" for v in blind_res.visits)

    # 3. Visits with identical planned_at timestamps (zero interval between anchors)
    same_time = base_plan.departure_at
    equal_visits = tuple(
        replace(v, planned_at=same_time + timedelta(seconds=10))
        for v in base_plan.visits[:3]
    )
    equal_plan = replace(base_plan, visits=equal_visits)
    away = (65.500, 57.100)
    obs_equal = (
        _obs(same_time, equal_visits[0].coordinates),
        _obs(same_time + timedelta(seconds=10), away),
        _obs(same_time + timedelta(seconds=20), equal_visits[2].coordinates),
    )
    res_equal = analyse_stops(equal_plan, obs_equal, rules)
    assert [v.status for v in res_equal.visits] == ["confirmed", "missed", "confirmed"]

    # 4. Exact expected timestamp matches an observation timestamp in _has_coverage
    v0, v1, v2, *_ = base_plan.visits
    obs_exact_expected = (
        _obs(v0.planned_at, v0.coordinates),
        # Observation at v1.planned_at, far from v1, surrounded by >30s gaps
        _obs(v1.planned_at, away),
    )
    res_uncovered_exact = analyse_stops(base_plan, obs_exact_expected, rules)
    assert res_uncovered_exact.visits[1].status == "unconfirmed"

    obs_covered_exact = (
        _obs(v0.planned_at, v0.coordinates),
        _obs(v1.planned_at - timedelta(seconds=20), away),
        _obs(v1.planned_at, away),
        _obs(v2.planned_at, v2.coordinates),
    )
    res_covered_exact = analyse_stops(base_plan, obs_covered_exact, rules)
    assert res_covered_exact.visits[1].status == "missed"


def test_m5_streaming_lifecycle_pending_to_confirmed_and_final_resolution() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0, max_gps_gap_s=30.0)
    service = StopControlService()

    start_cmd = ControlStart(
        run_id="r-live",
        run_trip_id="rt-live",
        plan=plan,
        rules=rules,
    )
    initial = service.start_control(start_cmd)
    assert initial.run_id == "r-live"
    assert initial.run_trip_id == "rt-live"
    assert initial.stops.confirmed_count == 0
    assert initial.stops.planned_count == 5
    assert initial.stops.confirmed_fraction == 0.0
    assert [v.status for v in initial.stops.visits] == ["pending"] * 5

    # Idempotent start_control with identical parameters returns current state
    assert service.start_control(start_cmd) == initial

    v0, v1, _v2, v3, v4 = plan.visits
    away = (65.500, 57.100)

    # Point 1 confirms v0 -> emits 1 VisitUpdate; remaining visits stay "pending"
    u1 = service.ingest_point(
        GpsPoint("r-live", "rt-live", "b1", 1, v0.planned_at, v0.coordinates, 0.0, None)
    )
    assert len(u1) == 1
    assert u1[0] == VisitUpdate(
        run_id="r-live",
        run_trip_id="rt-live",
        visit=service.get_result("r-live", "rt-live").stops.visits[0],
    )
    assert u1[0].visit.status == "confirmed"
    mid_state = service.get_result("r-live", "rt-live")
    assert [v.status for v in mid_state.stops.visits] == [
        "confirmed",
        "pending",
        "pending",
        "pending",
        "pending",
    ]

    # Duplicate point with identical content is ignored and emits no updates
    assert (
        service.ingest_point(
            GpsPoint(
                "r-live", "rt-live", "b1", 1, v0.planned_at, v0.coordinates, 0.0, None
            )
        )
        == ()
    )

    # Points 2..4 cover v1 away from v1, then jump over v2 to confirm v3 and v4
    pts = [
        (2, v1.planned_at - timedelta(seconds=15), away),
        (3, v1.planned_at, away),
        (4, v1.planned_at + timedelta(seconds=15), away),
        (5, v3.planned_at + timedelta(seconds=10), v3.coordinates),
        (6, v4.planned_at, v4.coordinates),
    ]
    live_updates: list[VisitUpdate] = []
    for seq, at, coord in pts:
        live_updates.extend(
            service.ingest_point(
                GpsPoint("r-live", "rt-live", "b1", seq, at, coord, 5.0, 90.0)
            )
        )
    assert [u.visit.visit_id for u in live_updates] == ["v7-university", "v7-finish"]

    # Before TripFinished, unvisited stops are still pending
    before_finish = service.get_result("r-live", "rt-live")
    assert [v.status for v in before_finish.stops.visits] == [
        "confirmed",
        "pending",
        "pending",
        "confirmed",
        "confirmed",
    ]

    # Finish trip -> pending stops resolve to missed (v1) or unconfirmed (v2)
    finished = service.finish_trip(
        TripFinished("r-live", "rt-live", v4.planned_at, last_seq=6)
    )
    assert [v.status for v in finished.stops.visits] == [
        "confirmed",
        "missed",
        "unconfirmed",
        "confirmed",
        "confirmed",
    ]
    assert finished.stops.confirmed_count == 3
    assert finished.stops.confirmed_fraction == pytest.approx(0.6)

    # Repeating identical TripFinished is idempotent
    assert (
        service.finish_trip(
            TripFinished("r-live", "rt-live", v4.planned_at, last_seq=6)
        )
        == finished
    )


def test_m5_out_of_order_seq_arrival_and_schema_roundtrip() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    service = StopControlService()

    start_payload = {
        "run_id": "r-oo",
        "run_trip_id": "rt-oo",
        "plan": {
            "trip_id": plan.trip_id,
            "route_id": plan.route_id,
            "direction_id": plan.direction_id,
            "plan_version": plan.plan_version,
            "timezone": plan.timezone,
            "departure_at": plan.departure_at.isoformat(),
            "geometry": {
                "type": "LineString",
                "coordinates": [list(c) for c in plan.geometry.coordinates],
            },
            "stops": [
                {
                    "stop_id": s.stop_id,
                    "name": s.name,
                    "coordinates": list(s.coordinates),
                }
                for s in plan.stops
            ],
            "visits": [
                {
                    "position": v.position,
                    "visit_id": v.visit_id,
                    "stop_id": v.stop_id,
                    "stop_name": v.stop_name,
                    "coordinates": list(v.coordinates),
                    "event": v.event,
                    "planned_at": v.planned_at.isoformat(),
                    "source": v.source,
                }
                for v in plan.visits
            ],
        },
        "rules": {
            "route_tolerance_m": rules.route_tolerance_m,
            "stop_radius_m": rules.stop_radius_m,
            "max_gps_gap_s": rules.max_gps_gap_s,
            "early_tolerance_s": rules.early_tolerance_s,
            "late_tolerance_s": rules.late_tolerance_s,
            "min_confirmed_fraction": rules.min_confirmed_fraction,
            "fail_on_deviation": rules.fail_on_deviation,
            "fail_on_schedule_violation": rules.fail_on_schedule_violation,
            "match_tolerance_s": rules.match_tolerance_s,
        },
    }
    start_schema = ControlStartSchema.model_validate(start_payload)
    service.start_control(to_domain_control_start(start_schema))

    v0, v1, *_ = plan.visits
    # Point 2 and TripFinished(last_seq=2) arrive BEFORE Point 1
    p2_schema = GpsPointSchema(
        run_id="r-oo",
        run_trip_id="rt-oo",
        bus_id="b1",
        seq=2,
        observed_at=v1.planned_at,
        coordinates=v1.coordinates,
        speed_mps=3.0,
        heading_deg=180.0,
    )
    assert service.ingest_point(to_domain_gps_point(p2_schema)) == ()

    fin_schema = TripFinishedSchema(
        run_id="r-oo",
        run_trip_id="rt-oo",
        finished_at=v1.planned_at,
        last_seq=2,
    )
    partial = service.finish_trip(to_domain_trip_finished(fin_schema))
    assert all(v.status == "pending" for v in partial.stops.visits)

    # Missing Point 1 arrives -> prefix 1..2 becomes contiguous and completes the trip!
    p1_schema = GpsPointSchema(
        run_id="r-oo",
        run_trip_id="rt-oo",
        bus_id="b1",
        seq=1,
        observed_at=v0.planned_at,
        coordinates=v0.coordinates,
        speed_mps=0.0,
        heading_deg=None,
    )
    updates = service.ingest_point(to_domain_gps_point(p1_schema))
    assert len(updates) == 5
    for u in updates:
        u_schema = VisitUpdateSchema.from_domain(u)
        assert u_schema.run_id == "r-oo"

    final = service.get_result("r-oo", "rt-oo")
    fin_out_schema = StopControlFinishedSchema.from_domain(final)
    dumped = fin_out_schema.model_dump()
    assert dumped["stops"]["confirmed_count"] == 2
    assert dumped["stops"]["planned_count"] == 5
    assert [v["status"] for v in dumped["stops"]["visits"]] == [
        "confirmed",
        "confirmed",
        "unconfirmed",
        "unconfirmed",
        "unconfirmed",
    ]


def test_m5_service_validation_errors_and_di_provider() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    service = StopControlService()

    async def check_di() -> StopControlService:
        container = make_container()
        try:
            return await container.get(StopControlService)
        finally:
            await container.close()

    di_service = asyncio.run(check_di())
    assert isinstance(di_service, StopControlService)

    with pytest.raises(DomainValidationError) as exc_start:
        service.start_control(ControlStart("   ", "rt1", plan, rules))
    assert exc_start.value.code == "invalid_control_start"

    with pytest.raises(DomainValidationError) as exc_eval_id:
        service.evaluate_track("", "rt1", plan, (), rules)
    assert exc_eval_id.value.code == "invalid_control_start"

    for invalid_rules in (
        replace(rules, stop_radius_m=0.0),
        replace(rules, max_gps_gap_s=-1.0),
        replace(rules, early_tolerance_s=-0.1),
        replace(rules, late_tolerance_s=-0.1),
        replace(rules, min_confirmed_fraction=1.5),
        replace(rules, route_tolerance_m=float("nan")),
    ):
        with pytest.raises(DomainValidationError) as exc_rules:
            service.evaluate_track("r1", "rt1", plan, (), invalid_rules)
        assert exc_rules.value.code == "invalid_rules"

    dup_visits = (
        plan.visits[0],
        replace(plan.visits[1], visit_id=plan.visits[0].visit_id),
    )
    with pytest.raises(DomainValidationError) as exc_dup_v:
        service.evaluate_track("r1", "rt1", replace(plan, visits=dup_visits), (), rules)
    assert exc_dup_v.value.code == "duplicate_visit_id"

    bad_coord_visits = (replace(plan.visits[0], coordinates=(200.0, 57.0)),)
    with pytest.raises(DomainValidationError) as exc_coord:
        service.evaluate_reference(replace(plan, visits=bad_coord_visits), {}, rules)
    assert exc_coord.value.code == "invalid_stop_coordinates"


def test_m5_service_session_conflicts_and_helpers() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    service = StopControlService()

    with pytest.raises(EntityNotFoundError):
        service.get_result("missing", "rt1")
    with pytest.raises(EntityNotFoundError):
        service.ingest_point(
            GpsPoint(
                "missing",
                "rt1",
                "b1",
                1,
                plan.departure_at,
                (65.5, 57.1),
                0.0,
                None,
            )
        )
    with pytest.raises(EntityNotFoundError):
        service.finish_trip(TripFinished("missing", "rt1", plan.departure_at, 0))

    service.start_control(ControlStart("r1", "rt1", plan, rules))
    with pytest.raises(EntityConflictError) as exc_start_conflict:
        service.start_control(
            ControlStart("r1", "rt1", plan, _default_rules(stop_radius_m=50.0))
        )
    assert exc_start_conflict.value.code == "control_already_started"

    t0 = plan.departure_at
    c0 = plan.visits[0].coordinates
    for bad_pt in (
        GpsPoint("r1", "rt1", "b1", 0, t0, c0, 0.0, None),
        GpsPoint("r1", "rt1", "b1", 1, t0, (190.0, 57.0), 0.0, None),
        GpsPoint("r1", "rt1", "b1", 1, t0, c0, -1.0, None),
        GpsPoint("r1", "rt1", "b1", 1, t0, c0, 0.0, 360.0),
    ):
        with pytest.raises(DomainValidationError) as exc_pt:
            service.ingest_point(bad_pt)
        assert exc_pt.value.code == "invalid_gps_point"

    service.ingest_point(GpsPoint("r1", "rt1", "b1", 1, t0, c0, 0.0, None))

    with pytest.raises(EntityConflictError) as exc_pt_conflict:
        service.ingest_point(GpsPoint("r1", "rt1", "b1", 1, t0, c0, 5.0, None))
    assert exc_pt_conflict.value.code == "conflicting_gps_point"

    with pytest.raises(DomainValidationError) as exc_ts:
        service.ingest_point(
            GpsPoint("r1", "rt1", "b1", 2, t0 - timedelta(seconds=1), c0, 0.0, None)
        )
    assert exc_ts.value.code == "out_of_order_timestamp"

    with pytest.raises(DomainValidationError):
        service.finish_trip(TripFinished("r1", "rt1", t0, -1))
    with pytest.raises(DomainValidationError) as exc_exceeds:
        service.finish_trip(TripFinished("r1", "rt1", t0, 0))
    assert exc_exceeds.value.code == "gps_seq_exceeds_last_seq"

    service.finish_trip(TripFinished("r1", "rt1", t0, 1))
    with pytest.raises(EntityConflictError) as exc_fin_conflict:
        service.finish_trip(TripFinished("r1", "rt1", t0, 2))
    assert exc_fin_conflict.value.code == "conflicting_trip_finish"

    with pytest.raises(DomainValidationError) as exc_after_fin:
        service.ingest_point(
            GpsPoint("r1", "rt1", "b1", 2, t0 + timedelta(seconds=5), c0, 0.0, None)
        )
    assert exc_after_fin.value.code == "gps_seq_exceeds_last_seq"

    batch_res = service.evaluate_track("r-b", "rt-b", plan, (_obs(t0, c0),), rules)
    assert isinstance(batch_res, StopControlFinished)
    assert batch_res.stops.confirmed_count == 1

    ref_res = service.evaluate_reference(plan, {plan.visits[0].visit_id: t0}, rules)
    assert ref_res.confirmed_count == 1
    assert ref_res.visits[1].status == "missed"
    assert pending_stops(plan).confirmed_count == 0
    assert analyse_stops_live(plan, (), rules).visits[0].status == "pending"
    assert LineStringGeometry(coordinates=(c0, c0)).type == "LineString"

    with pytest.raises(ValidationError):
        TripFinishedSchema.model_validate(
            {
                "run_id": "r1",
                "run_trip_id": "rt1",
                "finished_at": "2026-11-28T18:50:00",  # naive datetime rejected
                "last_seq": 1,
            }
        )


def test_m5_anomalies_and_boundary_conditions_comprehensive() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(stop_radius_m=25.0, max_gps_gap_s=30.0)
    v0, v1, v2, v3, v4 = plan.visits
    away = (65.500, 57.100)

    # 1. Exact boundary of max_gps_gap_s: 30.0s is covered (missed), 30.001s is not
    obs_exact_gap = (
        _obs(v0.planned_at, v0.coordinates),
        _obs(v1.planned_at - timedelta(seconds=15), away),
        _obs(v1.planned_at + timedelta(seconds=15), away),  # 30.0s covering v1
        _obs(v2.planned_at - timedelta(seconds=15), away),
        _obs(
            v2.planned_at + timedelta(seconds=15, milliseconds=1), away
        ),  # 30.001s over v2
        _obs(v3.planned_at, v3.coordinates),
    )
    res_gap_bounds = analyse_stops(plan, obs_exact_gap, rules)
    assert res_gap_bounds.visits[0].status == "confirmed"
    assert res_gap_bounds.visits[1].status == "missed"
    assert res_gap_bounds.visits[2].status == "unconfirmed"
    assert res_gap_bounds.visits[3].status == "confirmed"

    # 2. Only following anchor confirmed (first stop missed with dense coverage)
    obs_only_following = (
        _obs(v0.planned_at - timedelta(seconds=10), away),
        _obs(v0.planned_at + timedelta(seconds=10), away),
        _obs(v1.planned_at, v1.coordinates),
    )
    res_only_following = analyse_stops(plan, obs_only_following, rules)
    assert res_only_following.visits[0].status == "missed"
    assert res_only_following.visits[1].status == "confirmed"
    assert res_only_following.visits[2].status == "unconfirmed"

    # 3. No anchors confirmed at all, but track has coverage over v0's planned time
    obs_no_anchors = (
        _obs(v0.planned_at - timedelta(seconds=10), away),
        _obs(v0.planned_at + timedelta(seconds=10), away),
    )
    res_no_anchors = analyse_stops(plan, obs_no_anchors, rules)
    assert res_no_anchors.confirmed_count == 0
    assert res_no_anchors.confirmed_fraction == 0.0
    assert res_no_anchors.visits[0].status == "missed"
    assert [v.status for v in res_no_anchors.visits[1:]] == ["unconfirmed"] * 4

    # 4. Multiple identical timestamps at the same stop and across stops
    obs_same_timestamp = (
        _obs(v0.planned_at, v0.coordinates),
        _obs(v0.planned_at, v0.coordinates),
        _obs(v0.planned_at, v1.coordinates),
    )
    res_same_ts = analyse_stops(plan, obs_same_timestamp, rules)
    assert res_same_ts.visits[0].status == "confirmed"
    assert res_same_ts.visits[0].observed_at == v0.planned_at
    assert res_same_ts.visits[1].status == "confirmed"
    assert res_same_ts.visits[1].observed_at == v0.planned_at

    # 5. Consecutive visits to the SAME stop_id in the plan (V0=station, V1=station)
    consecutive_same_stop_visits = (
        v0,
        replace(v1, stop_id=v0.stop_id, coordinates=v0.coordinates),
        v2,
    )
    consec_plan = replace(plan, visits=consecutive_same_stop_visits)
    # Leaving and re-entering confirms V1 after V0
    obs_leave_and_reenter = (
        _obs(v0.planned_at, v0.coordinates),
        _obs(v0.planned_at + timedelta(seconds=5), v0.coordinates),
        _obs(v0.planned_at + timedelta(seconds=30), away),
        _obs(v1.planned_at, v0.coordinates),
        _obs(v2.planned_at, v2.coordinates),
    )
    res_consec = analyse_stops(consec_plan, obs_leave_and_reenter, rules)
    assert [v.status for v in res_consec.visits] == [
        "confirmed",
        "confirmed",
        "confirmed",
    ]
    assert res_consec.visits[0].observed_at == v0.planned_at
    assert res_consec.visits[1].observed_at == v1.planned_at

    # 6. Out-of-order geographical visitation (bus visits V2 before V1)
    obs_out_of_order_geo = (
        _obs(v0.planned_at, v0.coordinates),
        # Premature visit to v2 before v1 advances next_visit past v1
        _obs(v1.planned_at, v2.coordinates),
        _obs(v3.planned_at, v3.coordinates),
        _obs(v4.planned_at, v4.coordinates),
    )
    res_geo = analyse_stops(plan, obs_out_of_order_geo, rules)
    assert res_geo.visits[0].status == "confirmed"
    assert res_geo.visits[1].status == "unconfirmed"
    assert res_geo.visits[2].status == "confirmed"
    assert res_geo.visits[3].status == "confirmed"
    assert res_geo.visits[4].status == "confirmed"


def test_m5_keeps_deferred_repeat_before_a_later_confirmed_stop() -> None:
    plan = _build_loop_plan()
    first, skipped, later, _, repeat = plan.visits
    repeat = replace(repeat, planned_at=skipped.planned_at)
    skipped = replace(skipped, planned_at=first.planned_at + timedelta(seconds=45))
    plan = replace(plan, visits=(first, skipped, repeat, later))
    away = (65.500, 57.100)
    observations = (
        _obs(first.planned_at, first.coordinates),
        _obs(first.planned_at + timedelta(seconds=40), away),
        _obs(first.planned_at + timedelta(seconds=60), away),
        _obs(repeat.planned_at, repeat.coordinates),
        _obs(later.planned_at, later.coordinates),
    )
    result = analyse_stops(plan, observations, _default_rules())
    assert [visit.status for visit in result.visits] == [
        "confirmed",
        "missed",
        "confirmed",
        "confirmed",
    ]
    assert result.confirmed_fraction == 0.75
    assert result.visits[2].observed_at == repeat.planned_at
    assert result.visits[2].schedule_status == "on_time"
