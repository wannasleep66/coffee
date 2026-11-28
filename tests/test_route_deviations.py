from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.db.seeds.trip_plans import build_urban_catalog
from app.modules.route_deviations.control import (
    analyse_reference_route,
    analyse_route,
)
from app.modules.route_deviations.domain import (
    ControlStart,
    DistanceSample,
    Episode,
    Gap,
    GpsPoint,
    Observation,
    RouteUpdate,
    Rules,
    TripFinished,
)
from app.modules.route_deviations.schemas import (
    ControlStartSchema,
    GpsPointSchema,
    RouteResultSchema,
    RouteUpdateSchema,
    TripFinishedSchema,
    to_domain_control_start,
    to_domain_gps_point,
    to_domain_trip_finished,
)
from app.modules.route_deviations.service import RouteDeviationService
from app.modules.trip_plans.domain import (
    PlannedStopVisit,
    ResolvedTripPlan,
    StopPoint,
)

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
    route_tolerance_m: float = 50.0,
    max_gps_gap_s: float = 30.0,
) -> Rules:
    return Rules(
        route_tolerance_m=route_tolerance_m,
        stop_radius_m=25.0,
        max_gps_gap_s=max_gps_gap_s,
        early_tolerance_s=60.0,
        late_tolerance_s=120.0,
        min_confirmed_fraction=1.0,
        fail_on_deviation=True,
        fail_on_schedule_violation=True,
        match_tolerance_s=15.0,
    )


def _obs(
    at: datetime,
    coordinates: tuple[float, float],
    speed_mps: float = 5.0,
) -> Observation:
    return Observation(
        observed_at=at,
        coordinates=coordinates,
        speed_mps=speed_mps,
        heading_deg=90.0,
    )


def test_m4_f06_single_outlier_is_smoothed_to_estimated_without_false_episode() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(route_tolerance_m=50.0, max_gps_gap_s=30.0)
    start = plan.departure_at
    on_route = plan.visits[0].coordinates
    outlier_coord = (66.0, 58.0)

    observations = (
        _obs(start, on_route),
        _obs(start + timedelta(seconds=5), on_route),
        _obs(start + timedelta(seconds=10), outlier_coord),
        _obs(start + timedelta(seconds=15), on_route),
        _obs(start + timedelta(seconds=20), on_route),
    )

    result = analyse_route(plan, observations, rules)
    assert result.episodes == ()
    assert result.gaps == ()
    assert len(result.distances) == 5

    outlier_sample = result.distances[2]
    assert outlier_sample.at == start + timedelta(seconds=10)
    assert outlier_sample.quality == "estimated"
    assert outlier_sample.coordinates == on_route
    assert outlier_sample.distance_m is not None
    assert outlier_sample.distance_m <= rules.route_tolerance_m

    for idx in (0, 1, 3, 4):
        assert result.distances[idx].quality == "observed"


def test_m4_f06_gps_noise_oscillation_smoothing_suppresses_false_alarm() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(route_tolerance_m=50.0, max_gps_gap_s=30.0)
    start = plan.departure_at
    c0, c1, *_ = plan.geometry.coordinates
    mid_lon = (c0[0] + c1[0]) / 2
    mid_lat = (c0[1] + c1[1]) / 2
    # ~68m perpendicular oscillation around the route segment
    north_noise = (mid_lon - 0.00080, mid_lat + 0.00050)
    south_noise = (mid_lon + 0.00080, mid_lat - 0.00050)

    observations = (
        _obs(start, (mid_lon, mid_lat)),
        _obs(start + timedelta(seconds=5), north_noise),
        _obs(start + timedelta(seconds=10), south_noise),
        _obs(start + timedelta(seconds=15), north_noise),
        _obs(start + timedelta(seconds=20), (mid_lon, mid_lat)),
    )

    result = analyse_route(plan, observations, rules)
    assert result.episodes == ()
    assert all(sample.quality == "observed" for sample in result.distances)
    assert any(
        (sample.distance_m or 0) > rules.route_tolerance_m
        for sample in result.distances
    )


def test_m4_f06_interpolation_of_missed_points_and_unconfirmed_gps_gaps() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(route_tolerance_m=50.0, max_gps_gap_s=30.0)
    start = plan.departure_at
    c0 = plan.visits[0].coordinates
    c1 = plan.visits[1].coordinates
    c2 = plan.visits[2].coordinates

    observations = (
        _obs(start, c0),
        _obs(start + timedelta(seconds=5), c0),
        _obs(start + timedelta(seconds=10), c0),
        # 20s interval (>= 2 * 5s cadence, <= 30s max_gps_gap_s) -> 3 estimated points
        _obs(start + timedelta(seconds=30), c1),
        _obs(start + timedelta(seconds=35), c1),
        # 60s interval (> 30s max_gps_gap_s) -> unconfirmed sample and Gap
        _obs(start + timedelta(seconds=95), c2),
    )

    result = analyse_route(plan, observations, rules)
    qualities = [s.quality for s in result.distances]
    assert qualities.count("estimated") == 3
    assert qualities.count("unconfirmed") == 1
    assert qualities.count("observed") == 6

    unconfirmed = next(s for s in result.distances if s.quality == "unconfirmed")
    assert unconfirmed.coordinates is None
    assert unconfirmed.distance_m is None
    assert unconfirmed.at == start + timedelta(seconds=65)

    assert len(result.gaps) == 1
    gap = result.gaps[0]
    assert gap.from_at == start + timedelta(seconds=35)
    assert gap.to_at == start + timedelta(seconds=95)
    assert gap.from_visit_id == "v7-stroitel"
    assert gap.to_visit_id == "v7-university"


def test_confirmed_deviation_requires_an_observed_return() -> None:
    plan = _build_loop_plan()
    start = plan.departure_at
    lon, lat = plan.visits[0].coordinates
    coordinates = (
        (lon, lat),
        (lon, lat - 0.001),
        (lon, lat - 0.00051),
        (lon, lat - 0.0005),
        (lon, lat),
    )
    observations = tuple(
        _obs(start + timedelta(seconds=5 * index), coordinate)
        for index, coordinate in enumerate(coordinates)
    )
    (episode,) = analyse_route(plan, observations, _default_rules()).episodes
    assert episode.ended_at == observations[-1].observed_at
    assert episode.return_coordinates == coordinates[-1]


def test_m4_f06_f09_two_detours_and_open_episode_during_streaming() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(route_tolerance_m=50.0, max_gps_gap_s=30.0)
    service = RouteDeviationService()
    start_cmd = ControlStart(
        run_id="r1",
        run_trip_id="rt1",
        plan=plan,
        rules=rules,
    )

    initial = service.start_control(start_cmd)
    assert initial.distances == ()
    assert initial.episodes == ()
    # Idempotent start with identical ControlStart
    assert service.start_control(start_cmd) == initial

    t0 = plan.departure_at
    v0 = plan.visits[0].coordinates
    v1 = plan.visits[1].coordinates
    off1 = (65.560, 57.152)
    off2 = (65.525, 57.160)

    pts = [
        (1, t0, v0),
        (2, t0 + timedelta(seconds=5), off1),
        (3, t0 + timedelta(seconds=10), off1),
    ]
    updates: list[RouteUpdate] = []
    for seq, at, coord in pts:
        updates.extend(
            service.ingest_point(GpsPoint("r1", "rt1", "b1", seq, at, coord, 6.0, 90.0))
        )

    # Duplicate point is ignored
    dup_updates = service.ingest_point(
        GpsPoint("r1", "rt1", "b1", 3, pts[-1][1], pts[-1][2], 6.0, 90.0)
    )
    assert dup_updates == ()

    mid_res = service.get_result("r1", "rt1")
    assert len(mid_res.episodes) == 1
    open_ep = mid_res.episodes[0]
    assert open_ep.ended_at is None
    assert open_ep.duration_s is None
    assert open_ep.end_reason is None
    assert open_ep.return_coordinates is None
    assert open_ep.from_visit_id == "v7-start"
    assert open_ep.to_visit_id == "v7-stroitel"
    assert any(isinstance(u.change, Episode) for u in updates)

    # Return to route and then perform a second detour without returning before trip end
    more_pts = [
        (4, t0 + timedelta(seconds=15), v1),
        (5, t0 + timedelta(seconds=20), off2),
        (6, t0 + timedelta(seconds=25), off2),
    ]
    for seq, at, coord in more_pts:
        service.ingest_point(GpsPoint("r1", "rt1", "b1", seq, at, coord, 6.0, 90.0))

    before_finish = service.get_result("r1", "rt1")
    assert len(before_finish.episodes) == 2
    assert before_finish.episodes[0].event_id == open_ep.event_id
    assert before_finish.episodes[0].end_reason == "returned"
    assert before_finish.episodes[0].ended_at == t0 + timedelta(seconds=15)
    assert before_finish.episodes[0].duration_s == 10.0
    assert before_finish.episodes[0].return_coordinates == v1
    assert before_finish.episodes[1].ended_at is None
    assert before_finish.episodes[1].end_reason is None

    final = service.finish_trip(
        TripFinished("r1", "rt1", t0 + timedelta(seconds=25), 6)
    )
    assert len(final.episodes) == 2
    assert final.episodes[1].end_reason == "trip_ended"
    assert final.episodes[1].ended_at == t0 + timedelta(seconds=25)
    assert final.episodes[1].duration_s == 5.0
    assert final.episodes[1].return_coordinates is None
    assert final.episodes[1].from_visit_id == "v7-stroitel"
    assert final.episodes[1].to_visit_id == "v7-square"


def test_m4_out_of_order_points_and_schema_roundtrip() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    service = RouteDeviationService()

    start_schema = ControlStartSchema.model_validate(
        {
            "run_id": "r-schema",
            "run_trip_id": "rt-schema",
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
    )
    domain_start = to_domain_control_start(start_schema)
    service.start_control(domain_start)

    t0 = plan.departure_at
    v0 = plan.visits[0].coordinates
    off = (65.560, 57.152)

    # Point 2 arrives before Point 1, and TripFinished arrives before Point 1
    p2_schema = GpsPointSchema(
        run_id="r-schema",
        run_trip_id="rt-schema",
        bus_id="b1",
        seq=2,
        observed_at=t0 + timedelta(seconds=50),
        coordinates=off,
        speed_mps=4.0,
        heading_deg=90.0,
    )
    p3_schema = GpsPointSchema(
        run_id="r-schema",
        run_trip_id="rt-schema",
        bus_id="b1",
        seq=3,
        observed_at=t0 + timedelta(seconds=55),
        coordinates=off,
        speed_mps=4.0,
        heading_deg=90.0,
    )
    assert service.ingest_point(to_domain_gps_point(p2_schema)) == ()
    assert service.ingest_point(to_domain_gps_point(p3_schema)) == ()

    fin_schema = TripFinishedSchema(
        run_id="r-schema",
        run_trip_id="rt-schema",
        finished_at=t0 + timedelta(seconds=55),
        last_seq=3,
    )
    partial_fin = service.finish_trip(to_domain_trip_finished(fin_schema))
    assert partial_fin.distances == ()

    # Now Point 1 arrives -> prefix 1..3 becomes contiguous and completes trip
    p1_schema = GpsPointSchema(
        run_id="r-schema",
        run_trip_id="rt-schema",
        bus_id="b1",
        seq=1,
        observed_at=t0,
        coordinates=v0,
        speed_mps=0.0,
        heading_deg=None,
    )
    updates = service.ingest_point(to_domain_gps_point(p1_schema))
    assert updates
    for u in updates:
        validated_u = RouteUpdateSchema.from_domain(u)
        assert validated_u.run_id == "r-schema"

    final_res = service.get_result("r-schema", "rt-schema")
    res_schema = RouteResultSchema.from_domain(final_res)
    dumped = res_schema.model_dump(by_alias=True)
    assert len(dumped["gaps"]) == 1
    assert "from" in dumped["gaps"][0]
    assert "to" in dumped["gaps"][0]
    assert len(dumped["episodes"]) == 1
    assert dumped["episodes"][0]["end_reason"] == "trip_ended"


def test_m4_service_error_invariants_and_reference_evaluation() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    service = RouteDeviationService()

    with pytest.raises(DomainValidationError):
        service.start_control(ControlStart("", "rt1", plan, rules))

    bad_rules = _default_rules(route_tolerance_m=-10.0)
    with pytest.raises(DomainValidationError):
        service.evaluate_track("r1", "rt1", plan, (), bad_rules)

    with pytest.raises(EntityNotFoundError):
        service.get_result("missing", "rt1")
    with pytest.raises(EntityNotFoundError):
        service.ingest_point(
            GpsPoint(
                "missing", "rt1", "b1", 1, plan.departure_at, (65.5, 57.1), 0, None
            )
        )
    with pytest.raises(EntityNotFoundError):
        service.finish_trip(TripFinished("missing", "rt1", plan.departure_at, 0))

    service.start_control(ControlStart("r1", "rt1", plan, rules))
    with pytest.raises(EntityConflictError):
        service.start_control(
            ControlStart("r1", "rt1", plan, _default_rules(route_tolerance_m=100.0))
        )

    t0 = plan.departure_at
    v0 = plan.visits[0].coordinates
    service.ingest_point(GpsPoint("r1", "rt1", "b1", 1, t0, v0, 0.0, None))

    # Conflicting point under same seq
    with pytest.raises(EntityConflictError):
        service.ingest_point(GpsPoint("r1", "rt1", "b1", 1, t0, v0, 9.0, None))

    # Timestamp earlier than previous seq
    with pytest.raises(DomainValidationError):
        service.ingest_point(
            GpsPoint("r1", "rt1", "b1", 2, t0 - timedelta(seconds=5), v0, 0.0, None)
        )

    service.finish_trip(TripFinished("r1", "rt1", t0, 1))
    with pytest.raises(EntityConflictError):
        service.finish_trip(TripFinished("r1", "rt1", t0, 2))
    with pytest.raises(DomainValidationError):
        service.ingest_point(
            GpsPoint("r1", "rt1", "b1", 2, t0 + timedelta(seconds=5), v0, 0.0, None)
        )

    # Reference route evaluation confirms a single point outside corridor
    ref_res = service.evaluate_reference(
        plan,
        (
            _obs(t0, v0),
            _obs(t0 + timedelta(seconds=5), (66.0, 58.0)),
            _obs(t0 + timedelta(seconds=10), v0),
        ),
        rules,
    )
    assert ref_res.distances == ()
    assert len(ref_res.episodes) == 1
    assert isinstance(ref_res.episodes[0], Episode)
    assert isinstance(
        service.evaluate_track(
            "r-batch", "rt-batch", plan, (_obs(t0, v0),), rules
        ).distances[0],
        DistanceSample,
    )
    assert Gap(t0, t0, None, None).from_at == t0
    assert analyse_reference_route(plan, (_obs(t0, v0),), rules).episodes == ()
