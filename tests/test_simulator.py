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
from app.modules.simulator.domain import (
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
    SimulationAssignment,
    SimulationClock,
    SimulationStart,
    SimulationStop,
    TrafficScenarioEvent,
    TripFinished,
    TripStarted,
)
from app.modules.simulator.engine import (
    build_polyline_profile,
    compute_bearing_deg,
    min_distance_to_profile_m,
    simulate_run,
)
from app.modules.simulator.schemas import (
    GpsPointSchema,
    GroundTruthSchema,
    SimulationClockSchema,
    SimulationRunResultSchema,
    SimulationStartSchema,
    SimulationStopSchema,
    TripFinishedSchema,
    TripStartedSchema,
    to_domain_simulation_start,
)
from app.modules.simulator.service import SimulatorService
from app.modules.trip_plans.domain import (
    DirectionRoadNetwork,
    LineStringGeometry,
    PlannedStopVisit,
    ResolvedTripPlan,
    RoadNodePoint,
    RoadSegment,
    StopPoint,
)
from app.modules.trip_plans.graph import (
    build_detour_path,
    haversine_distance_m,
)

TZ = ZoneInfo("Asia/Yekaterinburg")


def _build_loop_assignment(
    run_id: str = "r1",
    run_trip_id: str = "rt1",
    bus_id: str = "b1",
    direction_id: str = "d7-loop",
    trip_id: str = "t101",
) -> SimulationAssignment:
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
    planned_visits: list[PlannedStopVisit] = []
    for pos, v in enumerate(direction.visits, start=1):
        stop = stops_by_id[v.stop_id]
        sched = schedule_by_visit[v.visit_id]
        planned_visits.append(
            PlannedStopVisit(
                position=pos,
                visit_id=v.visit_id,
                stop_id=v.stop_id,
                stop_name=stop.name,
                coordinates=stop.coordinates,
                event=sched.event,
                planned_at=sched.planned_at,
                source=sched.source,
            )
        )

    plan = ResolvedTripPlan(
        trip_id=trip.trip_id,
        route_id=direction.route_id,
        direction_id=direction.direction_id,
        plan_version=direction.plan_version,
        timezone=direction.timezone,
        departure_at=trip.departure_at,
        geometry=direction.geometry,
        stops=tuple(unique_stops),
        visits=tuple(planned_visits),
    )

    edges = tuple(e for e in catalog.road_edges if e.direction_id == direction_id)
    node_ids = {e.from_node_id for e in edges} | {e.to_node_id for e in edges}
    nodes = tuple(n for n in catalog.road_nodes if n.node_id in node_ids)
    network = DirectionRoadNetwork(
        direction_id=direction_id,
        plan_version=direction.plan_version,
        nodes=nodes,
        edges=edges,
    )
    execution = AssignedTrip(
        run_id=run_id,
        run_trip_id=run_trip_id,
        bus_id=bus_id,
        trip_id=trip.trip_id,
        route_id=direction.route_id,
        direction_id=direction.direction_id,
        plan_version=direction.plan_version,
        state="scheduled",
    )
    return SimulationAssignment(
        execution=execution,
        plan=plan,
        network=network,
        detours={},
    )


def _default_motion(
    gps_interval_s: float = 5.0,
    dwell_s: float = 15.0,
    gps_jitter_m: float = 0.0,
    speed_variation_mps: float = 0.4,
) -> MotionConfig:
    return MotionConfig(
        gps_interval_s=gps_interval_s,
        max_speed_mps=14.0,
        acceleration_mps2=1.2,
        braking_mps2=1.6,
        dwell_s=dwell_s,
        speed_variation_mps=speed_variation_mps,
        gps_jitter_m=gps_jitter_m,
    )


def test_m2_f02_simulates_multiple_buses_with_dynamics_and_dwell() -> None:
    a1 = _build_loop_assignment(run_id="r1", run_trip_id="rt1", bus_id="b1")
    a2 = _build_loop_assignment(run_id="r1", run_trip_id="rt2", bus_id="b2")
    start = SimulationStart(
        run_id="r1",
        assignments=(a1, a2),
        motion=_default_motion(gps_interval_s=5.0, dwell_s=15.0, gps_jitter_m=1.5),
        scenario=(),
    )

    result = simulate_run(start)
    assert result.run_id == "r1"
    assert result.state == "completed"
    assert len(result.trips) == 2
    assert len(result.clocks) > 10

    for trip in result.trips:
        assert trip.execution.state == "completed"
        assert trip.finished is not None
        assert trip.finished.last_seq == len(trip.gps_points)
        assert trip.started.actual_start == a1.plan.departure_at

        seqs = [pt.seq for pt in trip.gps_points]
        assert seqs == list(range(1, len(trip.gps_points) + 1))

        speeds = [pt.speed_mps for pt in trip.gps_points]
        assert speeds[0] == 0.0
        assert max(speeds) > 2.0
        assert max(speeds) <= start.motion.max_speed_mps
        assert speeds.count(0.0) >= 4

        for pt in trip.gps_points:
            assert pt.heading_deg is None or (0.0 <= pt.heading_deg < 360.0)
            GpsPointSchema.model_validate(pt, from_attributes=True)

        assert all(v.actual_at is not None for v in trip.ground_truth.visits)
        assert len(trip.ground_truth.visits) == 5
        assert trip.ground_truth.events == ()


def test_m2_f03_traffic_slows_bus_and_records_reference_event() -> None:
    a1 = _build_loop_assignment()
    baseline = simulate_run(
        SimulationStart(
            run_id="r1",
            assignments=(a1,),
            motion=_default_motion(speed_variation_mps=0.0),
            scenario=(),
        )
    )
    with_traffic = simulate_run(
        SimulationStart(
            run_id="r1",
            assignments=(a1,),
            motion=_default_motion(speed_variation_mps=0.0),
            scenario=(
                TrafficScenarioEvent(
                    scenario_id="sc-jam",
                    bus_id="b1",
                    offset_s=60.0,
                    duration_s=180.0,
                    speed_factor=0.35,
                ),
            ),
        )
    )

    base_trip = baseline.trips[0]
    jam_trip = with_traffic.trips[0]
    assert jam_trip.ground_truth.actual_end > base_trip.ground_truth.actual_end

    events = jam_trip.ground_truth.events
    assert len(events) == 1
    jam_ev = events[0]
    assert jam_ev.kind == "traffic"
    assert jam_ev.scenario_id == "sc-jam"
    assert jam_ev.started_at == a1.plan.departure_at + timedelta(seconds=60)
    assert jam_ev.ended_at == a1.plan.departure_at + timedelta(seconds=240)


def test_m2_f03_early_and_late_shift_schedule_and_emit_reference_events() -> None:
    a1 = _build_loop_assignment(run_id="r-shift")
    result = simulate_run(
        SimulationStart(
            run_id="r-shift",
            assignments=(a1,),
            motion=_default_motion(speed_variation_mps=0.0),
            scenario=(
                EarlyScenarioEvent(
                    scenario_id="sc-early",
                    bus_id="b1",
                    visit_id="v7-stroitel",
                    advance_s=90.0,
                ),
                LateScenarioEvent(
                    scenario_id="sc-late",
                    bus_id="b1",
                    visit_id="v7-university",
                    delay_s=240.0,
                ),
            ),
        )
    )
    trip = result.trips[0]
    visits_by_id = {v.visit_id: v for v in trip.ground_truth.visits}
    planned_by_id = {v.visit_id: v.planned_at for v in a1.plan.visits}

    stroitel_actual = visits_by_id["v7-stroitel"].actual_at
    univ_actual = visits_by_id["v7-university"].actual_at
    assert stroitel_actual is not None
    assert univ_actual is not None
    assert stroitel_actual < planned_by_id["v7-stroitel"]
    assert univ_actual > planned_by_id["v7-university"]

    kinds = {ev.kind: ev for ev in trip.ground_truth.events}
    assert "early" in kinds
    assert kinds["early"].visit_id == "v7-stroitel"
    assert kinds["early"].started_at == stroitel_actual
    assert "late" in kinds
    assert kinds["late"].visit_id == "v7-university"
    assert kinds["late"].started_at == univ_actual


def test_m2_f03_detour_changes_path_skips_stop_and_emits_missed_stop() -> None:
    base_assignment = _build_loop_assignment(run_id="r-detour")
    detour_path = build_detour_path(base_assignment.network)
    assignment_with_detour = SimulationAssignment(
        execution=base_assignment.execution,
        plan=base_assignment.plan,
        network=base_assignment.network,
        detours={"sc-detour": detour_path},
    )

    result = simulate_run(
        SimulationStart(
            run_id="r-detour",
            assignments=(assignment_with_detour,),
            motion=_default_motion(),
            scenario=(
                DetourScenarioEvent(
                    scenario_id="sc-detour",
                    bus_id="b1",
                    exit_node_id=detour_path.exit_node_id,
                    rejoin_node_id=detour_path.rejoin_node_id,
                ),
            ),
        )
    )
    trip = result.trips[0]
    visits_by_id = {v.visit_id: v.actual_at for v in trip.ground_truth.visits}
    assert visits_by_id["v7-start"] is not None
    assert visits_by_id["v7-stroitel"] is not None
    assert visits_by_id["v7-square"] is None
    assert visits_by_id["v7-university"] is not None
    assert visits_by_id["v7-finish"] is not None

    plan_profile = build_polyline_profile(base_assignment.plan.geometry)
    max_dev_m = max(
        min_distance_to_profile_m(pos.coordinates, plan_profile)
        for pos in trip.ground_truth.path
    )
    assert max_dev_m > 100.0

    event_kinds = {ev.kind: ev for ev in trip.ground_truth.events}
    assert "detour" in event_kinds
    assert event_kinds["detour"].scenario_id == "sc-detour"
    assert "missed_stop" in event_kinds
    assert event_kinds["missed_stop"].visit_id == "v7-square"


def test_m2_f04_gps_loss_noise_and_outlier_preserve_ground_truth() -> None:
    a1 = _build_loop_assignment(run_id="r-gps")
    loss_start_s = 60.0
    loss_dur_s = 90.0
    noise_start_s = 200.0
    noise_dur_s = 60.0
    outlier_s = 400.0

    result = simulate_run(
        SimulationStart(
            run_id="r-gps",
            assignments=(a1,),
            motion=_default_motion(gps_interval_s=5.0, gps_jitter_m=0.0),
            scenario=(
                GpsLossScenarioEvent(
                    scenario_id="s-loss",
                    bus_id="b1",
                    offset_s=loss_start_s,
                    duration_s=loss_dur_s,
                ),
                GpsNoiseScenarioEvent(
                    scenario_id="s-noise",
                    bus_id="b1",
                    offset_s=noise_start_s,
                    duration_s=noise_dur_s,
                    max_offset_m=30.0,
                ),
                GpsOutlierScenarioEvent(
                    scenario_id="s-outlier",
                    bus_id="b1",
                    offset_s=outlier_s,
                    offset_m=180.0,
                ),
            ),
        )
    )
    trip = result.trips[0]
    dep = a1.plan.departure_at

    assert len(trip.ground_truth.path) > len(trip.gps_points)

    loss_from = dep + timedelta(seconds=loss_start_s)
    loss_to = dep + timedelta(seconds=loss_start_s + loss_dur_s)
    for pt in trip.gps_points:
        assert not (loss_from <= pt.observed_at < loss_to)

    gt_by_time = {pos.at: pos.coordinates for pos in trip.ground_truth.path}
    noise_from = dep + timedelta(seconds=noise_start_s)
    noise_to = dep + timedelta(seconds=noise_start_s + noise_dur_s)
    noise_displacements = [
        haversine_distance_m(pt.coordinates, gt_by_time[pt.observed_at])
        for pt in trip.gps_points
        if noise_from <= pt.observed_at < noise_to
    ]
    assert noise_displacements
    assert all(8.0 <= d <= 32.0 for d in noise_displacements)

    outlier_at = dep + timedelta(seconds=outlier_s)
    outlier_pt = next(pt for pt in trip.gps_points if pt.observed_at == outlier_at)
    outlier_disp = haversine_distance_m(
        outlier_pt.coordinates,
        gt_by_time[outlier_at],
    )
    assert 170.0 <= outlier_disp <= 190.0

    ref_kinds = {ev.kind for ev in trip.ground_truth.events}
    assert ref_kinds == {"gps_loss", "gps_noise", "gps_outlier"}


def test_total_gps_loss_sets_last_seq_zero() -> None:
    a1 = _build_loop_assignment(run_id="r-blind")
    result = simulate_run(
        SimulationStart(
            run_id="r-blind",
            assignments=(a1,),
            motion=_default_motion(gps_interval_s=10.0),
            scenario=(
                GpsLossScenarioEvent(
                    scenario_id="s-total-loss",
                    bus_id="b1",
                    offset_s=0.0,
                    duration_s=100_000.0,
                ),
            ),
        )
    )
    trip = result.trips[0]
    assert trip.gps_points == ()
    assert trip.finished is not None
    assert trip.finished.last_seq == 0
    assert len(trip.ground_truth.path) > 10


def test_service_lifecycle_step_and_stop_preserves_accumulated_points() -> None:
    service = SimulatorService()
    a1 = _build_loop_assignment(run_id="r-live")
    start = SimulationStart(
        run_id="r-live",
        assignments=(a1,),
        motion=_default_motion(gps_interval_s=10.0),
        scenario=(),
    )

    initial = service.start_run(start)
    assert initial.state == "running"
    assert len(initial.clocks) == 1
    assert len(initial.trips[0].gps_points) == 1
    assert initial.trips[0].execution.state == "running"
    assert initial.trips[0].finished is None

    stepped = service.advance_run("r-live", steps=5)
    assert stepped.state == "running"
    assert len(stepped.clocks) == 6
    assert len(stepped.trips[0].gps_points) == 6

    stopped = service.stop_run(SimulationStop(run_id="r-live"))
    assert stopped.state == "stopped"
    assert stopped.trips[0].execution.state == "interrupted"
    assert stopped.trips[0].finished is None
    assert len(stopped.trips[0].gps_points) == 6

    pts = service.get_trip_points("r-live", "rt1")
    gt = service.get_trip_ground_truth("r-live", "rt1")
    assert len(pts) == 6
    assert len(gt.path) == 6


def test_anomaly_and_edge_case_validations() -> None:
    a1 = _build_loop_assignment(run_id="r-err", bus_id="b1")
    a1_dup = _build_loop_assignment(run_id="r-err", bus_id="b1", run_trip_id="rt2")

    with pytest.raises(DomainValidationError) as exc_empty:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=(),
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_empty.value.code == "empty_assignments"

    with pytest.raises(DomainValidationError) as exc_dup_bus:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=(a1, a1_dup),
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_dup_bus.value.code == "duplicate_bus_assignment"

    with pytest.raises(DomainValidationError) as exc_dup_sc:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=(a1,),
                motion=_default_motion(),
                scenario=(
                    GpsLossScenarioEvent(
                        scenario_id="dup",
                        bus_id="b1",
                        offset_s=10.0,
                        duration_s=10.0,
                    ),
                    GpsOutlierScenarioEvent(
                        scenario_id="dup",
                        bus_id="b1",
                        offset_s=20.0,
                        offset_m=50.0,
                    ),
                ),
            )
        )
    assert exc_dup_sc.value.code == "duplicate_scenario_id"

    with pytest.raises(DomainValidationError) as exc_unassigned_bus:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=(a1,),
                motion=_default_motion(),
                scenario=(
                    GpsLossScenarioEvent(
                        scenario_id="s1",
                        bus_id="b999",
                        offset_s=10.0,
                        duration_s=10.0,
                    ),
                ),
            )
        )
    assert exc_unassigned_bus.value.code == "scenario_bus_not_assigned"

    with pytest.raises(DomainValidationError) as exc_bad_visit:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=(a1,),
                motion=_default_motion(),
                scenario=(
                    EarlyScenarioEvent(
                        scenario_id="s-early",
                        bus_id="b1",
                        visit_id="non-existent-visit",
                        advance_s=30.0,
                    ),
                ),
            )
        )
    assert exc_bad_visit.value.code == "visit_not_found"

    with pytest.raises(DomainValidationError):
        build_polyline_profile(LineStringGeometry(coordinates=((65.53, 57.15),)))

    assert compute_bearing_deg((65.53, 57.15), (65.53, 57.15)) is None


def test_service_errors_and_pydantic_contract_schemas() -> None:
    service = SimulatorService()
    with pytest.raises(EntityNotFoundError):
        service.get_run("missing")
    with pytest.raises(EntityNotFoundError):
        service.advance_run("missing")
    with pytest.raises(EntityNotFoundError):
        service.stop_run(SimulationStop(run_id="missing"))

    a1 = _build_loop_assignment(run_id="r-done")
    start = SimulationStart(
        run_id="r-done",
        assignments=(a1,),
        motion=_default_motion(gps_interval_s=300.0),
        scenario=(),
    )
    service.generate(start)

    with pytest.raises(EntityConflictError):
        service.advance_run("r-done")
    with pytest.raises(EntityConflictError):
        service.stop_run(SimulationStop(run_id="r-done"))
    with pytest.raises(EntityNotFoundError):
        service.get_trip_points("r-done", "missing-trip")
    with pytest.raises(EntityNotFoundError):
        service.get_trip_ground_truth("r-done", "missing-trip")

    run_result = service.get_run("r-done")
    validated = SimulationRunResultSchema.model_validate(
        run_result, from_attributes=True
    )
    assert validated.run_id == "r-done"
    assert validated.state == "completed"
    SimulationClockSchema.model_validate(run_result.clocks[0], from_attributes=True)
    TripStartedSchema.model_validate(run_result.trips[0].started, from_attributes=True)
    GroundTruthSchema.model_validate(
        run_result.trips[0].ground_truth, from_attributes=True
    )
    assert run_result.trips[0].finished is not None
    TripFinishedSchema.model_validate(
        run_result.trips[0].finished, from_attributes=True
    )

    with pytest.raises(ValidationError):
        SimulationStartSchema.model_validate(
            {
                "run_id": "r-bad-detour",
                "assignments": [],
                "motion": {
                    "gps_interval_s": 5,
                    "max_speed_mps": 12,
                    "acceleration_mps2": 1,
                    "braking_mps2": 1.5,
                    "dwell_s": 15,
                    "speed_variation_mps": 0.5,
                    "gps_jitter_m": 2,
                },
                "scenario": [
                    {
                        "scenario_id": "d1",
                        "bus_id": "b1",
                        "kind": "detour",
                        "exit_node_id": 101002,
                    }
                ],
            }
        )

    stop_schema = SimulationStopSchema(run_id="r-done")
    assert stop_schema.run_id == "r-done"
    assert isinstance(datetime.now(TZ), datetime)
    assert callable(to_domain_simulation_start)


def test_schema_roundtrip_and_edge_cases_in_simulation() -> None:
    a1 = _build_loop_assignment()
    detour_path = build_detour_path(a1.network)
    payload = {
        "run_id": "r-roundtrip",
        "assignments": [
            {
                "execution": {
                    "run_id": "r-roundtrip",
                    "run_trip_id": "rt1",
                    "bus_id": "b1",
                    "trip_id": a1.plan.trip_id,
                    "route_id": a1.plan.route_id,
                    "direction_id": a1.plan.direction_id,
                    "plan_version": a1.plan.plan_version,
                    "state": "scheduled",
                },
                "plan": {
                    "trip_id": a1.plan.trip_id,
                    "route_id": a1.plan.route_id,
                    "direction_id": a1.plan.direction_id,
                    "plan_version": a1.plan.plan_version,
                    "timezone": a1.plan.timezone,
                    "departure_at": a1.plan.departure_at.isoformat(),
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [list(c) for c in a1.plan.geometry.coordinates],
                    },
                    "stops": [
                        {
                            "stop_id": s.stop_id,
                            "name": s.name,
                            "coordinates": list(s.coordinates),
                        }
                        for s in a1.plan.stops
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
                        for v in a1.plan.visits
                    ],
                },
                "network": {
                    "direction_id": a1.network.direction_id,
                    "plan_version": a1.network.plan_version,
                    "nodes": [
                        {
                            "node_id": n.node_id,
                            "coordinates": list(n.coordinates),
                        }
                        for n in a1.network.nodes
                    ],
                    "edges": [
                        {
                            "edge_id": e.edge_id,
                            "direction_id": e.direction_id,
                            "way_id": e.way_id,
                            "from_node_id": e.from_node_id,
                            "to_node_id": e.to_node_id,
                            "highway": e.highway,
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    list(c) for c in e.geometry.coordinates
                                ],
                            },
                            "on_plan": e.on_plan,
                        }
                        for e in a1.network.edges
                    ],
                },
                "detours": {
                    "sc-det": {
                        "direction_id": detour_path.direction_id,
                        "plan_version": detour_path.plan_version,
                        "exit_node_id": detour_path.exit_node_id,
                        "rejoin_node_id": detour_path.rejoin_node_id,
                        "bypassed_edge_ids": list(detour_path.bypassed_edge_ids),
                        "detour_edge_ids": list(detour_path.detour_edge_ids),
                        "full_edge_ids": list(detour_path.full_edge_ids),
                        "detour_geometry": {
                            "type": "LineString",
                            "coordinates": [
                                list(c) for c in detour_path.detour_geometry.coordinates
                            ],
                        },
                        "full_geometry": {
                            "type": "LineString",
                            "coordinates": [
                                list(c) for c in detour_path.full_geometry.coordinates
                            ],
                        },
                        "detour_length_m": detour_path.detour_length_m,
                        "full_length_m": detour_path.full_length_m,
                    }
                },
            }
        ],
        "motion": {
            "gps_interval_s": 10,
            "max_speed_mps": 12,
            "acceleration_mps2": 1.0,
            "braking_mps2": 1.5,
            "dwell_s": 0,
            "speed_variation_mps": 0,
            "gps_jitter_m": 0,
        },
        "scenario": [
            {
                "scenario_id": "sc-tr",
                "bus_id": "b1",
                "kind": "traffic",
                "offset_s": 10,
                "duration_s": 20,
                "speed_factor": 0.5,
            },
            {
                "scenario_id": "sc-early",
                "bus_id": "b1",
                "kind": "early",
                "visit_id": "v7-stroitel",
                "advance_s": 5000,
            },
            {
                "scenario_id": "sc-late",
                "bus_id": "b1",
                "kind": "late",
                "visit_id": "v7-university",
                "delay_s": 30,
            },
            {
                "scenario_id": "sc-det",
                "bus_id": "b1",
                "kind": "detour",
            },
            {
                "scenario_id": "sc-loss-future",
                "bus_id": "b1",
                "kind": "gps_loss",
                "offset_s": 999999,
                "duration_s": 30,
            },
            {
                "scenario_id": "sc-noise",
                "bus_id": "b1",
                "kind": "gps_noise",
                "offset_s": 20,
                "duration_s": 20,
                "max_offset_m": 15,
            },
            {
                "scenario_id": "sc-out",
                "bus_id": "b1",
                "kind": "gps_outlier",
                "offset_s": 40,
                "offset_m": 90,
            },
        ],
    }

    parsed_schema = SimulationStartSchema.model_validate(payload)
    domain_start = to_domain_simulation_start(parsed_schema)
    result = simulate_run(domain_start)
    trip = result.trips[0]

    visit_times = [
        v.actual_at for v in trip.ground_truth.visits if v.actual_at is not None
    ]
    assert visit_times == sorted(visit_times)
    assert len(set(visit_times)) == len(visit_times)

    ref_ids = [ev.scenario_id for ev in trip.ground_truth.events]
    assert "sc-loss-future" not in ref_ids

    partial_result = simulate_run(domain_start, stop_after_s=30.0)
    assert partial_result.state == "stopped"
    assert partial_result.trips[0].execution.state == "interrupted"
    assert partial_result.trips[0].finished is None
    assert all(
        ev.kind != "missed_stop" for ev in partial_result.trips[0].ground_truth.events
    )


def test_multi_bus_staggered_fleet_and_100_buses_simulation() -> None:
    assignments_staggered = (
        _build_loop_assignment(
            run_id="r-fleet",
            run_trip_id="rt-in-1",
            bus_id="b-in-1",
            direction_id="d30-inbound",
            trip_id="t302",
        ),
        _build_loop_assignment(
            run_id="r-fleet",
            run_trip_id="rt-out-1",
            bus_id="b-out-1",
            direction_id="d30-outbound",
            trip_id="t301",
        ),
        _build_loop_assignment(
            run_id="r-fleet",
            run_trip_id="rt-in-2",
            bus_id="b-in-2",
            direction_id="d30-inbound",
            trip_id="t304",
        ),
    )

    service = SimulatorService()
    start_staggered = SimulationStart(
        run_id="r-fleet",
        assignments=assignments_staggered,
        motion=_default_motion(gps_interval_s=30.0),
        scenario=(),
    )

    snap0 = service.start_run(start_staggered)
    states0 = {t.execution.bus_id: t.execution.state for t in snap0.trips}
    assert states0["b-in-1"] == "running"
    assert states0["b-out-1"] == "scheduled"
    assert states0["b-in-2"] == "scheduled"

    mid_result = simulate_run(start_staggered, stop_after_s=300.0)
    assert mid_result.state == "stopped"
    mid_by_bus = {t.execution.bus_id: t for t in mid_result.trips}
    assert len(mid_by_bus["b-in-1"].gps_points) > 1
    assert mid_by_bus["b-out-1"].gps_points == ()
    assert mid_by_bus["b-in-2"].gps_points == ()

    full_fleet = service.generate(start_staggered)
    stream = service.get_event_stream("r-fleet")
    assert any(isinstance(ev, SimulationClock) for ev in stream)
    started_events = [ev for ev in stream if isinstance(ev, TripStarted)]
    finished_events = [ev for ev in stream if isinstance(ev, TripFinished)]
    gt_events = [ev for ev in stream if isinstance(ev, GroundTruth)]
    gps_events = [ev for ev in stream if isinstance(ev, GpsPoint)]
    assert len(started_events) == 3
    assert len(finished_events) == 3
    assert len(gt_events) == 3
    assert len(gps_events) == sum(len(t.gps_points) for t in full_fleet.trips)

    assignments_100 = tuple(
        _build_loop_assignment(
            run_id="r-100",
            run_trip_id=f"rt-{i}",
            bus_id=f"bus-{i}",
        )
        for i in range(1, 101)
    )
    res_100 = simulate_run(
        SimulationStart(
            run_id="r-100",
            assignments=assignments_100,
            motion=_default_motion(gps_interval_s=60.0, gps_jitter_m=2.0),
            scenario=(),
        )
    )
    assert len(res_100.trips) == 100
    assert all(t.execution.state == "completed" for t in res_100.trips)
    assert (
        res_100.trips[0].gps_points[1].coordinates
        != res_100.trips[1].gps_points[1].coordinates
    )

    bad_trip_id = (
        _build_loop_assignment(run_id="r-err", run_trip_id="dup-rt", bus_id="b1"),
        _build_loop_assignment(run_id="r-err", run_trip_id="dup-rt", bus_id="b2"),
    )
    with pytest.raises(DomainValidationError) as exc_dup_rt:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=bad_trip_id,
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_dup_rt.value.code == "duplicate_run_trip_id"

    bad_run_id = (
        _build_loop_assignment(run_id="wrong-run", run_trip_id="rt1", bus_id="b1"),
    )
    with pytest.raises(DomainValidationError) as exc_run_mismatch:
        simulate_run(
            SimulationStart(
                run_id="r-err",
                assignments=bad_run_id,
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_run_mismatch.value.code == "run_id_mismatch"


def test_critic_multiple_non_overlapping_detours_and_overlapping_rejection() -> None:
    base = _build_loop_assignment(run_id="r-multi-det")
    extra_node = RoadNodePoint(node_id=101999, coordinates=(65.530000, 57.153500))
    extra_edge_1 = RoadSegment(
        edge_id="e7-detour-second-1",
        direction_id="d7-loop",
        way_id=50901,
        from_node_id=101003,
        to_node_id=101999,
        highway="tertiary",
        geometry=LineStringGeometry(
            coordinates=((65.534410, 57.155320), (65.530000, 57.153500))
        ),
        on_plan=False,
    )
    extra_edge_2 = RoadSegment(
        edge_id="e7-detour-second-2",
        direction_id="d7-loop",
        way_id=50902,
        from_node_id=101999,
        to_node_id=101001,
        highway="tertiary",
        geometry=LineStringGeometry(
            coordinates=((65.530000, 57.153500), (65.534328, 57.145612))
        ),
        on_plan=False,
    )
    single_leg_detour = RoadSegment(
        edge_id="e7-detour-first-short",
        direction_id="d7-loop",
        way_id=50903,
        from_node_id=101001,
        to_node_id=101002,
        highway="residential",
        geometry=LineStringGeometry(
            coordinates=(
                (65.534328, 57.145612),
                (65.542500, 57.148000),
                (65.541840, 57.152410),
            )
        ),
        on_plan=False,
    )
    ext_network = DirectionRoadNetwork(
        direction_id="d7-loop",
        plan_version="v1",
        nodes=(*base.network.nodes, extra_node),
        edges=(
            *base.network.edges,
            single_leg_detour,
            extra_edge_1,
            extra_edge_2,
        ),
    )
    ext_assignment = SimulationAssignment(
        execution=base.execution,
        plan=base.plan,
        network=ext_network,
        detours={},
    )

    res = simulate_run(
        SimulationStart(
            run_id="r-multi-det",
            assignments=(ext_assignment,),
            motion=_default_motion(gps_interval_s=10.0),
            scenario=(
                DetourScenarioEvent(
                    scenario_id="det-1",
                    bus_id="b1",
                    exit_node_id=101001,
                    rejoin_node_id=101002,
                ),
                DetourScenarioEvent(
                    scenario_id="det-2",
                    bus_id="b1",
                    exit_node_id=101003,
                    rejoin_node_id=101001,
                ),
            ),
        )
    )
    trip = res.trips[0]
    detour_refs = [ev for ev in trip.ground_truth.events if ev.kind == "detour"]
    assert len(detour_refs) == 2
    assert {ev.scenario_id for ev in detour_refs} == {"det-1", "det-2"}
    assert detour_refs[0].started_at <= detour_refs[1].started_at

    missed_refs = [ev for ev in trip.ground_truth.events if ev.kind == "missed_stop"]
    assert len(missed_refs) == 1
    assert missed_refs[0].visit_id == "v7-university"
    assert missed_refs[0].scenario_id == "det-2"

    with pytest.raises(DomainValidationError) as exc_overlap:
        simulate_run(
            SimulationStart(
                run_id="r-multi-det",
                assignments=(ext_assignment,),
                motion=_default_motion(),
                scenario=(
                    DetourScenarioEvent(
                        scenario_id="det-a",
                        bus_id="b1",
                        exit_node_id=101002,
                        rejoin_node_id=101004,
                    ),
                    DetourScenarioEvent(
                        scenario_id="det-b",
                        bus_id="b1",
                        exit_node_id=101003,
                        rejoin_node_id=101001,
                    ),
                ),
            )
        )
    assert exc_overlap.value.code == "overlapping_detours"


def test_critic_outlier_during_gps_loss_and_multiple_outliers() -> None:
    a1 = _build_loop_assignment(run_id="r-out-loss")
    res = simulate_run(
        SimulationStart(
            run_id="r-out-loss",
            assignments=(a1,),
            motion=_default_motion(gps_interval_s=10.0, gps_jitter_m=0.0),
            scenario=(
                GpsLossScenarioEvent(
                    scenario_id="loss-1",
                    bus_id="b1",
                    offset_s=50.0,
                    duration_s=60.0,
                ),
                GpsOutlierScenarioEvent(
                    scenario_id="out-inside-loss",
                    bus_id="b1",
                    offset_s=70.0,
                    offset_m=150.0,
                ),
                GpsOutlierScenarioEvent(
                    scenario_id="out-same-time-1",
                    bus_id="b1",
                    offset_s=200.0,
                    offset_m=140.0,
                ),
                GpsOutlierScenarioEvent(
                    scenario_id="out-same-time-2",
                    bus_id="b1",
                    offset_s=200.0,
                    offset_m=140.0,
                ),
            ),
        )
    )
    trip = res.trips[0]
    gt_by_time = {pos.at: pos.coordinates for pos in trip.ground_truth.path}
    displaced_points = [
        pt
        for pt in trip.gps_points
        if haversine_distance_m(pt.coordinates, gt_by_time[pt.observed_at]) > 100.0
    ]
    assert len(displaced_points) == 3


def test_critic_strict_domain_and_service_invariants() -> None:
    base = _build_loop_assignment(run_id="r-critic")

    with pytest.raises(DomainValidationError) as exc_conflict_shift:
        simulate_run(
            SimulationStart(
                run_id="r-critic",
                assignments=(base,),
                motion=_default_motion(),
                scenario=(
                    EarlyScenarioEvent(
                        scenario_id="e1",
                        bus_id="b1",
                        visit_id="v7-stroitel",
                        advance_s=30.0,
                    ),
                    LateScenarioEvent(
                        scenario_id="l1",
                        bus_id="b1",
                        visit_id="v7-stroitel",
                        delay_s=45.0,
                    ),
                ),
            )
        )
    assert exc_conflict_shift.value.code == "conflicting_visit_schedule_events"

    with pytest.raises(DomainValidationError) as exc_bad_motion:
        simulate_run(
            SimulationStart(
                run_id="r-critic",
                assignments=(base,),
                motion=MotionConfig(
                    gps_interval_s=-5.0,
                    max_speed_mps=12.0,
                    acceleration_mps2=1.0,
                    braking_mps2=1.0,
                    dwell_s=10.0,
                    speed_variation_mps=0.0,
                    gps_jitter_m=0.0,
                ),
                scenario=(),
            )
        )
    assert exc_bad_motion.value.code == "invalid_motion_config"

    with pytest.raises(DomainValidationError) as exc_bad_stop:
        simulate_run(
            SimulationStart(
                run_id="r-critic",
                assignments=(base,),
                motion=_default_motion(),
                scenario=(),
            ),
            stop_after_s=-10.0,
        )
    assert exc_bad_stop.value.code == "invalid_stop_offset"

    mismatched_exec = SimulationAssignment(
        execution=AssignedTrip(
            run_id="r-critic",
            run_trip_id="rt1",
            bus_id="b1",
            trip_id="wrong-trip-id",
            route_id="r7",
            direction_id="d7-loop",
            plan_version="v1",
            state="scheduled",
        ),
        plan=base.plan,
        network=base.network,
        detours={},
    )
    with pytest.raises(DomainValidationError) as exc_plan_mismatch:
        simulate_run(
            SimulationStart(
                run_id="r-critic",
                assignments=(mismatched_exec,),
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_plan_mismatch.value.code == "assignment_plan_mismatch"

    mismatched_net = SimulationAssignment(
        execution=base.execution,
        plan=base.plan,
        network=DirectionRoadNetwork(
            direction_id="d30-outbound",
            plan_version="v1",
            nodes=base.network.nodes,
            edges=base.network.edges,
        ),
        detours={},
    )
    with pytest.raises(DomainValidationError) as exc_net_mismatch:
        simulate_run(
            SimulationStart(
                run_id="r-critic",
                assignments=(mismatched_net,),
                motion=_default_motion(),
                scenario=(),
            )
        )
    assert exc_net_mismatch.value.code == "network_plan_mismatch"

    with pytest.raises(DomainValidationError) as exc_zero_geom:
        build_polyline_profile(
            LineStringGeometry(coordinates=((65.53, 57.15), (65.53, 57.15)))
        )
    assert exc_zero_geom.value.code == "invalid_geometry"

    bearing_near_north = compute_bearing_deg(
        (65.530000, 57.150000),
        (65.5299999, 57.160000),
    )
    assert bearing_near_north is not None
    assert 0.0 <= bearing_near_north < 360.0

    service = SimulatorService()
    start = SimulationStart(
        run_id="r-critic",
        assignments=(base,),
        motion=_default_motion(gps_interval_s=30.0),
        scenario=(),
    )
    service.start_run(start)
    with pytest.raises(DomainValidationError) as exc_steps:
        service.advance_run("r-critic", steps=0)
    assert exc_steps.value.code == "invalid_steps"

    stopped1 = service.stop_run(SimulationStop(run_id="r-critic"))
    stopped2 = service.stop_run(SimulationStop(run_id="r-critic"))
    assert stopped1.state == "stopped"
    assert stopped2.state == "stopped"
    assert len(stopped1.clocks) == len(stopped2.clocks)


def test_critic_gps_imprecision_at_stops_curbside_offset_and_large_interval() -> None:
    base = _build_loop_assignment(run_id="r-stops-gps")

    curbside_visits = list(base.plan.visits)
    v_stroitel = curbside_visits[1]
    curbside_visits[1] = PlannedStopVisit(
        position=v_stroitel.position,
        visit_id=v_stroitel.visit_id,
        stop_id=v_stroitel.stop_id,
        stop_name=v_stroitel.stop_name,
        coordinates=(
            v_stroitel.coordinates[0] + 0.00015,
            v_stroitel.coordinates[1] + 0.00010,
        ),
        event=v_stroitel.event,
        planned_at=v_stroitel.planned_at,
        source=v_stroitel.source,
    )
    curbside_plan = ResolvedTripPlan(
        trip_id=base.plan.trip_id,
        route_id=base.plan.route_id,
        direction_id=base.plan.direction_id,
        plan_version=base.plan.plan_version,
        timezone=base.plan.timezone,
        departure_at=base.plan.departure_at,
        geometry=base.plan.geometry,
        stops=base.plan.stops,
        visits=tuple(curbside_visits),
    )
    curbside_assignment = SimulationAssignment(
        execution=base.execution,
        plan=curbside_plan,
        network=base.network,
        detours={},
    )

    jitter_m = 6.0
    res_jitter = simulate_run(
        SimulationStart(
            run_id="r-stops-gps",
            assignments=(curbside_assignment,),
            motion=_default_motion(
                gps_interval_s=5.0,
                dwell_s=15.0,
                gps_jitter_m=jitter_m,
            ),
            scenario=(),
        )
    )
    trip_jitter = res_jitter.trips[0]
    assert all(v.actual_at is not None for v in trip_jitter.ground_truth.visits)

    stop_coords = {v.visit_id: v.coordinates for v in curbside_plan.visits}
    pts_by_time = {pt.observed_at: pt for pt in trip_jitter.gps_points}
    for v_actual in trip_jitter.ground_truth.visits:
        assert v_actual.actual_at is not None
        pt_at_stop = pts_by_time[v_actual.actual_at]
        dist_m = haversine_distance_m(
            pt_at_stop.coordinates,
            stop_coords[v_actual.visit_id],
        )
        assert 0.0 < dist_m <= jitter_m + 1.0
        assert dist_m <= 25.0

    res_large_step = simulate_run(
        SimulationStart(
            run_id="r-stops-gps",
            assignments=(curbside_assignment,),
            motion=_default_motion(
                gps_interval_s=600.0,
                dwell_s=10.0,
                gps_jitter_m=3.0,
            ),
            scenario=(),
        )
    )
    trip_large = res_large_step.trips[0]
    large_visit_times = [v.actual_at for v in trip_large.ground_truth.visits]
    assert all(t is not None for t in large_visit_times)
    non_null_times = [t for t in large_visit_times if t is not None]
    assert non_null_times == sorted(non_null_times)
    assert len(set(non_null_times)) == len(non_null_times)
    assert (non_null_times[-1] - non_null_times[0]).total_seconds() <= 1800.0
