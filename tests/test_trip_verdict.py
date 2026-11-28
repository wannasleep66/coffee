import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.errors import DomainValidationError
from app.db.seeds.trip_plans import build_urban_catalog
from app.di import make_container
from app.modules.route_deviations.domain import RouteControlResult
from app.modules.runs.domain import (
    Decision,
    DetectedEvent,
    DistanceSample,
    Episode,
    EventKind,
    Gap,
    Match,
    Reason,
    RecordedAssignment,
    RecordedReferenceEvent,
    ReferenceEventKind,
    RouteResult,
    Rules,
    StopResult,
    VisitResult,
)
from app.modules.simulator.domain import (
    ActualPosition,
    ActualVisit,
    GroundTruth,
    ReferenceEvent,
)
from app.modules.trip_plans.domain import (
    PlannedStopVisit,
    ResolvedTripPlan,
    StopPoint,
)
from app.modules.trip_verdict.domain import (
    ComparisonInput,
    ComparisonSource,
    DecisionInput,
)
from app.modules.trip_verdict.schemas import (
    ComparisonInputSchema,
    DecisionInputSchema,
    comparison_to_schema,
    decision_to_schema,
    to_domain_comparison_input,
    to_domain_decision_input,
)
from app.modules.trip_verdict.service import (
    TripVerdictService,
    compare_trip,
    decide_trip,
    match_events,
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
    *,
    min_confirmed_fraction: float = 1.0,
    fail_on_deviation: bool = True,
    fail_on_schedule_violation: bool = True,
    match_tolerance_s: float = 15.0,
) -> Rules:
    return Rules(
        route_tolerance_m=50.0,
        stop_radius_m=25.0,
        max_gps_gap_s=30.0,
        early_tolerance_s=60.0,
        late_tolerance_s=120.0,
        min_confirmed_fraction=min_confirmed_fraction,
        fail_on_deviation=fail_on_deviation,
        fail_on_schedule_violation=fail_on_schedule_violation,
        match_tolerance_s=match_tolerance_s,
    )


def _all_confirmed_stops(plan: ResolvedTripPlan) -> StopResult:
    visits = tuple(
        VisitResult(
            visit_id=v.visit_id,
            stop_id=v.stop_id,
            planned_at=v.planned_at,
            status="confirmed",
            observed_at=v.planned_at,
            delta_s=0.0,
            schedule_status="on_time",
        )
        for v in plan.visits
    )
    return StopResult(
        visits=visits,
        confirmed_count=len(visits),
        planned_count=len(visits),
        confirmed_fraction=1.0 if visits else 0.0,
    )


def _episode(
    event_id: str,
    started_at: datetime,
    ended_at: datetime | None,
    from_visit_id: str = "v7-start",
    to_visit_id: str = "v7-stroitel",
) -> Episode:
    return Episode(
        event_id=event_id,
        from_visit_id=from_visit_id,
        to_visit_id=to_visit_id,
        started_at=started_at,
        ended_at=ended_at,
        duration_s=(ended_at - started_at).total_seconds()
        if ended_at is not None
        else None,
        max_distance_m=120.0,
        exit_coordinates=(65.54, 57.15),
        return_coordinates=(65.53, 57.15) if ended_at is not None else None,
        end_reason="returned" if ended_at is not None else None,
    )


def _ref_event(  # noqa: PLR0913
    assignment: RecordedAssignment,
    event_id: str,
    kind: ReferenceEventKind,
    started_at: datetime,
    ended_at: datetime | None = None,
    *,
    visit_id: str | None = None,
    scenario_id: str | None = "sc1",
) -> RecordedReferenceEvent:
    return RecordedReferenceEvent(
        assignment=assignment,
        event_id=event_id,
        scenario_id=scenario_id,
        kind=kind,
        started_at=started_at,
        ended_at=ended_at,
        coordinates=(65.53, 57.15),
        visit_id=visit_id,
    )


def _det_event(  # noqa: PLR0913
    assignment: RecordedAssignment,
    event_id: str,
    kind: EventKind,
    started_at: datetime,
    ended_at: datetime | None = None,
    *,
    visit_id: str | None = None,
) -> DetectedEvent:
    return DetectedEvent(
        assignment=assignment,
        event_id=event_id,
        kind=kind,
        started_at=started_at,
        ended_at=ended_at,
        coordinates=(65.53, 57.15),
        visit_id=visit_id,
    )


def test_m6_f08_verdict_and_explanation_for_each_rule_and_combinations() -> None:
    plan = _build_loop_plan()
    t0 = plan.departure_at
    clean_stops = _all_confirmed_stops(plan)
    clean_route = RouteResult(distances=(), episodes=())

    # 1. Clean trip passes with empty reasons
    pass_decision = decide_trip(_default_rules(), clean_route, clean_stops)
    assert pass_decision == Decision(verdict="pass", reasons=())

    # 2. 100% confirmed stops, but detour between stops -> fail_on_deviation
    ep1 = _episode("ep-1", t0 + timedelta(seconds=30), t0 + timedelta(seconds=90))
    ep2 = _episode("ep-2", t0 + timedelta(seconds=150), t0 + timedelta(seconds=210))
    route_with_detours = RouteResult(distances=(), episodes=(ep1, ep2))

    dev_fail = decide_trip(
        _default_rules(fail_on_deviation=True), route_with_detours, clean_stops
    )
    assert dev_fail.verdict == "fail"
    assert dev_fail.reasons == (
        Reason(
            rule="fail_on_deviation",
            required=False,
            actual=True,
            visit_ids=(),
            event_ids=("ep-1", "ep-2"),
        ),
    )

    # When fail_on_deviation=False, the same detours do not fail the trip
    dev_ignored = decide_trip(
        _default_rules(fail_on_deviation=False), route_with_detours, clean_stops
    )
    assert dev_ignored == Decision(verdict="pass", reasons=())

    # 3. Schedule violations (early and late) -> fail_on_schedule_violation
    visits_list = list(clean_stops.visits)
    visits_list[1] = replace(
        visits_list[1],
        observed_at=visits_list[1].planned_at - timedelta(seconds=90),
        delta_s=-90.0,
        schedule_status="early",
    )
    visits_list[3] = replace(
        visits_list[3],
        observed_at=visits_list[3].planned_at + timedelta(seconds=180),
        delta_s=180.0,
        schedule_status="late",
    )
    violated_stops = replace(clean_stops, visits=tuple(visits_list))

    sched_fail = decide_trip(
        _default_rules(fail_on_schedule_violation=True), clean_route, violated_stops
    )
    assert sched_fail.verdict == "fail"
    assert sched_fail.reasons == (
        Reason(
            rule="fail_on_schedule_violation",
            required=False,
            actual=True,
            visit_ids=("v7-stroitel", "v7-university"),
            event_ids=(),
        ),
    )

    # When fail_on_schedule_violation=False, early/late visits do not fail the trip
    sched_ignored = decide_trip(
        _default_rules(fail_on_schedule_violation=False), clean_route, violated_stops
    )
    assert sched_ignored == Decision(verdict="pass", reasons=())

    # 4. Combined failure: all 3 rules fire in deterministic order
    visits_mixed = list(violated_stops.visits)
    visits_mixed[2] = VisitResult(
        visit_id=visits_mixed[2].visit_id,
        stop_id=visits_mixed[2].stop_id,
        planned_at=visits_mixed[2].planned_at,
        status="missed",
    )
    visits_mixed[4] = VisitResult(
        visit_id=visits_mixed[4].visit_id,
        stop_id=visits_mixed[4].stop_id,
        planned_at=visits_mixed[4].planned_at,
        status="unconfirmed",
    )
    mixed_stops = StopResult(
        visits=tuple(visits_mixed),
        confirmed_count=3,
        planned_count=5,
        confirmed_fraction=0.6,
    )
    all_fail = decide_trip(
        _default_rules(
            min_confirmed_fraction=0.8,
            fail_on_deviation=True,
            fail_on_schedule_violation=True,
        ),
        route_with_detours,
        mixed_stops,
    )
    assert all_fail.verdict == "fail"
    assert [r.rule for r in all_fail.reasons] == [
        "min_confirmed_fraction",
        "fail_on_deviation",
        "fail_on_schedule_violation",
    ]
    assert all_fail.reasons[0] == Reason(
        rule="min_confirmed_fraction",
        required=0.8,
        actual=0.6,
        visit_ids=("v7-square", "v7-finish"),
        event_ids=(),
    )
    assert all_fail.reasons[1].event_ids == ("ep-1", "ep-2")
    assert all_fail.reasons[2].visit_ids == ("v7-stroitel", "v7-university")

    # Exact threshold boundary: confirmed_fraction == min_confirmed_fraction -> pass
    exact_threshold = decide_trip(
        _default_rules(
            min_confirmed_fraction=0.6,
            fail_on_deviation=False,
            fail_on_schedule_violation=False,
        ),
        clean_route,
        mixed_stops,
    )
    assert exact_threshold == Decision(verdict="pass", reasons=())


def test_m6_f13_event_matching_pairs_tolerances_ties_and_two_separate_detours() -> None:
    plan = _build_loop_plan()
    assignment = RecordedAssignment("r1", "rt1", "b1", plan)
    t0 = plan.departure_at

    # Two separate detours with return between them must be matched as two pairs
    ref_det_1 = _ref_event(
        assignment,
        "ref-det-1",
        "detour",
        t0 + timedelta(seconds=60),
        t0 + timedelta(seconds=120),
    )
    ref_det_2 = _ref_event(
        assignment,
        "ref-det-2",
        "detour",
        t0 + timedelta(seconds=240),
        t0 + timedelta(seconds=300),
    )
    det_dev_1 = _det_event(
        assignment,
        "det-dev-1",
        "deviation",
        t0 + timedelta(seconds=65),
        t0 + timedelta(seconds=125),
    )
    det_dev_2 = _det_event(
        assignment,
        "det-dev-2",
        "deviation",
        t0 + timedelta(seconds=235),
        t0 + timedelta(seconds=295),
    )

    # gps_loss -> gps_gap at exact match_tolerance_s boundary (15.0s apart -> matched)
    ref_loss_ok = _ref_event(
        assignment,
        "ref-loss-ok",
        "gps_loss",
        t0 + timedelta(seconds=400),
        t0 + timedelta(seconds=430),
    )
    det_gap_ok = _det_event(
        assignment,
        "det-gap-ok",
        "gps_gap",
        t0 + timedelta(seconds=445),
        t0 + timedelta(seconds=470),
    )

    # gps_loss -> gps_gap at 15.001s apart -> missed + false_positive
    ref_loss_far = _ref_event(
        assignment,
        "ref-loss-far",
        "gps_loss",
        t0 + timedelta(seconds=600),
        t0 + timedelta(seconds=620),
    )
    det_gap_far = _det_event(
        assignment,
        "det-gap-far",
        "gps_gap",
        t0 + timedelta(seconds=635, milliseconds=1),
        t0 + timedelta(seconds=650),
    )

    # Visit events: must match visit_id as well as kind and interval
    ref_missed_v1 = _ref_event(
        assignment,
        "ref-missed-v1",
        "missed_stop",
        t0 + timedelta(seconds=700),
        t0 + timedelta(seconds=700),
        visit_id="v7-stroitel",
    )
    # Wrong visit_id at the exact same timestamp must NOT match ref_missed_v1
    det_missed_wrong_visit = _det_event(
        assignment,
        "det-missed-v2",
        "missed_stop",
        t0 + timedelta(seconds=700),
        t0 + timedelta(seconds=700),
        visit_id="v7-square",
    )

    # Unscored reference kinds: traffic, gps_noise, gps_outlier
    ref_traffic = _ref_event(
        assignment,
        "ref-traffic",
        "traffic",
        t0 + timedelta(seconds=10),
        t0 + timedelta(seconds=30),
    )
    ref_noise = _ref_event(
        assignment,
        "ref-noise",
        "gps_noise",
        t0 + timedelta(seconds=35),
        t0 + timedelta(seconds=50),
    )
    ref_outlier = _ref_event(
        assignment,
        "ref-outlier",
        "gps_outlier",
        t0 + timedelta(seconds=55),
        t0 + timedelta(seconds=55),
    )

    matches = match_events(
        reference_events=(
            ref_det_2,
            ref_det_1,
            ref_loss_ok,
            ref_loss_far,
            ref_missed_v1,
            ref_traffic,
            ref_noise,
            ref_outlier,
        ),
        detected_events=(
            det_dev_2,
            det_dev_1,
            det_gap_ok,
            det_gap_far,
            det_missed_wrong_visit,
        ),
        match_tolerance_s=15.0,
    )

    assert matches == (
        Match("unscored", "ref-traffic", None),
        Match("unscored", "ref-noise", None),
        Match("unscored", "ref-outlier", None),
        Match("matched", "ref-det-1", "det-dev-1"),
        Match("matched", "ref-det-2", "det-dev-2"),
        Match("matched", "ref-loss-ok", "det-gap-ok"),
        Match("missed", "ref-loss-far", None),
        Match("missed", "ref-missed-v1", None),
        Match("false_positive", None, "det-gap-far"),
        Match("false_positive", None, "det-missed-v2"),
    )


def test_m6_f13_tie_breaking_closest_start_then_smallest_event_id_and_single_use() -> (
    None
):
    plan = _build_loop_plan()
    assignment = RecordedAssignment("r1", "rt1", "b1", plan)
    t0 = plan.departure_at

    # Reference event at t0 + 100..160
    ref1 = _ref_event(
        assignment,
        "ref-1",
        "detour",
        t0 + timedelta(seconds=100),
        t0 + timedelta(seconds=160),
    )
    # Second reference event at t0 + 105..160
    ref2 = _ref_event(
        assignment,
        "ref-2",
        "detour",
        t0 + timedelta(seconds=105),
        t0 + timedelta(seconds=160),
    )

    # Two detected events equidistant (5s) from ref1.started_at (t0+95 and t0+105):
    # det-b at t0+95 and det-a at t0+105 -> tie-breaker selects smaller ID "det-a"
    # Then ref-2 gets remaining "det-b" because each event is used at most once.
    det_b = _det_event(
        assignment,
        "det-b",
        "deviation",
        t0 + timedelta(seconds=95),
        t0 + timedelta(seconds=150),
    )
    det_a = _det_event(
        assignment,
        "det-a",
        "deviation",
        t0 + timedelta(seconds=105),
        t0 + timedelta(seconds=150),
    )

    matches = match_events((ref2, ref1), (det_b, det_a), match_tolerance_s=15.0)
    assert matches == (
        Match("matched", "ref-1", "det-a"),
        Match("matched", "ref-2", "det-b"),
    )

    # Open-ended detected event (ended_at=None) overlaps with a later reference event
    ref_open = _ref_event(
        assignment, "ref-open", "gps_loss", t0 + timedelta(seconds=500), None
    )
    det_open = _det_event(
        assignment, "det-open", "gps_gap", t0 + timedelta(seconds=480), None
    )
    assert match_events((ref_open,), (det_open,), match_tolerance_s=0.0) == (
        Match("matched", "ref-open", "det-open"),
    )
    later_gap = _det_event(
        assignment,
        "det-later",
        "gps_gap",
        t0 + timedelta(seconds=510),
        t0 + timedelta(seconds=520),
    )
    assert match_events((ref_open,), (later_gap,), match_tolerance_s=0.0) == (
        Match("matched", "ref-open", "det-later"),
    )


def test_m6_visit_events_without_end_are_points() -> None:
    plan = _build_loop_plan()
    assignment = RecordedAssignment("r1", "rt1", "b1", plan)
    visit = plan.visits[0]
    reference = _ref_event(
        assignment, "ref", "late", visit.planned_at, visit_id=visit.visit_id
    )
    detected = _det_event(
        assignment,
        "det",
        "late",
        visit.planned_at + timedelta(seconds=5),
        visit_id=visit.visit_id,
    )
    unmatched = (Match("missed", "ref", None), Match("false_positive", None, "det"))
    assert match_events((reference,), (detected,), 0.0) == unmatched
    assert (
        match_events(
            (replace(reference, started_at=detected.started_at),),
            (replace(detected, started_at=reference.started_at),),
            0.0,
        )
        == unmatched
    )


def test_m6_f13_compare_two_verdicts_with_gps_loss_and_imported_without_truth() -> None:
    plan = _build_loop_plan()
    rules = _default_rules(min_confirmed_fraction=1.0)
    service = TripVerdictService()

    # Scenario: Bus visited all 5 stops on route and on time (reference = pass),
    # but GPS signal was lost over v7-square (unconfirmed -> observed = fail).
    visits = list(_all_confirmed_stops(plan).visits)
    visits[2] = VisitResult(
        visit_id="v7-square",
        stop_id="square",
        planned_at=plan.visits[2].planned_at,
        status="unconfirmed",
    )
    observed_stops = StopResult(
        visits=tuple(visits),
        confirmed_count=4,
        planned_count=5,
        confirmed_fraction=0.8,
    )
    route_ctrl = RouteControlResult(
        run_id="r1",
        run_trip_id="rt1",
        distances=(
            DistanceSample(
                plan.visits[0].planned_at,
                plan.visits[0].coordinates,
                0.0,
                "observed",
            ),
            DistanceSample(plan.visits[2].planned_at, None, None, "unconfirmed"),
            DistanceSample(
                plan.visits[-1].planned_at,
                plan.visits[-1].coordinates,
                0.0,
                "observed",
            ),
        ),
        gaps=(
            Gap(
                from_at=plan.visits[1].planned_at,
                to_at=plan.visits[3].planned_at,
                from_visit_id="v7-stroitel",
                to_visit_id="v7-university",
            ),
        ),
        episodes=(),
    )
    control_input = DecisionInput(
        run_id="r1",
        run_trip_id="rt1",
        rules=rules,
        route=route_ctrl,
        stops=observed_stops,
        plan=plan,
    )

    truth = GroundTruth(
        run_id="r1",
        run_trip_id="rt1",
        actual_start=plan.visits[0].planned_at,
        actual_end=plan.visits[-1].planned_at,
        path=tuple(
            ActualPosition(at=v.planned_at, coordinates=v.coordinates)
            for v in plan.visits
        ),
        visits=tuple(
            ActualVisit(visit_id=v.visit_id, actual_at=v.planned_at)
            for v in plan.visits
        ),
        events=(
            ReferenceEvent(
                run_id="r1",
                run_trip_id="rt1",
                bus_id="b1",
                trip_id=plan.trip_id,
                route_id=plan.route_id,
                direction_id=plan.direction_id,
                plan_version=plan.plan_version,
                event_id="ref-loss-1",
                scenario_id="s1",
                kind="gps_loss",
                started_at=plan.visits[1].planned_at + timedelta(seconds=10),
                ended_at=plan.visits[3].planned_at - timedelta(seconds=10),
                coordinates=plan.visits[2].coordinates,
                visit_id=None,
            ),
        ),
    )
    assignment = RecordedAssignment("r1", "rt1", "b1", plan)
    det_gap = DetectedEvent(
        assignment=assignment,
        event_id="det-gap-1",
        kind="gps_gap",
        started_at=plan.visits[1].planned_at,
        ended_at=plan.visits[3].planned_at,
        coordinates=plan.visits[1].coordinates,
        visit_id=None,
    )

    comp = service.compare(
        ComparisonInput(
            control=control_input,
            truth=truth,
            detected_events=(det_gap,),
        )
    )
    assert comp.available is True
    assert comp.observed is not None
    assert comp.observed.verdict == "fail"
    assert comp.observed.reasons == (
        Reason(
            rule="min_confirmed_fraction",
            required=1.0,
            actual=0.8,
            visit_ids=("v7-square",),
            event_ids=(),
        ),
    )
    assert comp.reference is not None
    assert comp.reference.verdict == "pass"
    assert comp.reference.reasons == ()
    assert comp.missing_observation_visit_ids == ("v7-square",)
    assert comp.matches == (Match("matched", "ref-loss-1", "det-gap-1"),)

    # Imported track without GroundTruth -> available=False, observed still available
    comp_imported = service.compare(
        ComparisonInput(
            control=control_input,
            truth=None,
            detected_events=(det_gap,),
        )
    )
    assert comp_imported.available is False
    assert comp_imported.observed == comp.observed
    assert comp_imported.reference is None
    assert comp_imported.reference_events == ()
    assert comp_imported.detected_events == ()
    assert comp_imported.matches == ()
    assert comp_imported.missing_observation_visit_ids == ()


def test_m6_schemas_roundtrip_and_di_container() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    stops = _all_confirmed_stops(plan)

    async def check_di() -> TripVerdictService:
        container = make_container()
        try:
            return await container.get(TripVerdictService)
        finally:
            await container.close()

    service = asyncio.run(check_di())
    assert isinstance(service, TripVerdictService)

    decision_payload = {
        "run_id": "r1",
        "run_trip_id": "rt1",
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
        "route": {
            "run_id": "r1",
            "run_trip_id": "rt1",
            "distances": [
                {
                    "at": plan.departure_at.isoformat(),
                    "coordinates": list(plan.visits[0].coordinates),
                    "distance_m": 0.0,
                    "quality": "observed",
                }
            ],
            "gaps": [
                {
                    "from": plan.departure_at.isoformat(),
                    "to": (plan.departure_at + timedelta(seconds=60)).isoformat(),
                    "from_visit_id": "v7-start",
                    "to_visit_id": "v7-stroitel",
                }
            ],
            "episodes": [
                {
                    "event_id": "ep-1",
                    "from_visit_id": "v7-start",
                    "to_visit_id": "v7-stroitel",
                    "started_at": plan.departure_at.isoformat(),
                    "ended_at": (plan.departure_at + timedelta(seconds=20)).isoformat(),
                    "duration_s": 20.0,
                    "max_distance_m": 80.0,
                    "exit_coordinates": [65.54, 57.15],
                    "return_coordinates": [65.53, 57.15],
                    "end_reason": "returned",
                }
            ],
        },
        "stops": {
            "visits": [
                {
                    "visit_id": v.visit_id,
                    "stop_id": v.stop_id,
                    "planned_at": v.planned_at.isoformat(),
                    "status": v.status,
                    "observed_at": v.observed_at.isoformat()
                    if v.observed_at is not None
                    else None,
                    "delta_s": v.delta_s,
                    "schedule_status": v.schedule_status,
                }
                for v in stops.visits
            ],
            "confirmed_count": stops.confirmed_count,
            "planned_count": stops.planned_count,
            "confirmed_fraction": stops.confirmed_fraction,
        },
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
    }

    dec_in_schema = DecisionInputSchema.model_validate(decision_payload)
    dec_domain = to_domain_decision_input(dec_in_schema)
    decision = service.decide(dec_domain)
    dec_out_schema = decision_to_schema(decision)
    assert dec_out_schema.verdict == "fail"
    assert dec_out_schema.reasons[0].rule == "fail_on_deviation"

    comp_payload = {
        "control": decision_payload,
        "truth": {
            "run_id": "r1",
            "run_trip_id": "rt1",
            "actual_start": plan.departure_at.isoformat(),
            "actual_end": plan.visits[-1].planned_at.isoformat(),
            "path": [
                {"at": v.planned_at.isoformat(), "coordinates": list(v.coordinates)}
                for v in plan.visits
            ],
            "visits": [
                {"visit_id": v.visit_id, "actual_at": v.planned_at.isoformat()}
                for v in plan.visits
            ],
            "events": [
                {
                    "run_id": "r1",
                    "run_trip_id": "rt1",
                    "bus_id": "b1",
                    "trip_id": plan.trip_id,
                    "route_id": plan.route_id,
                    "direction_id": plan.direction_id,
                    "plan_version": plan.plan_version,
                    "event_id": "ref-1",
                    "scenario_id": "sc-1",
                    "kind": "detour",
                    "started_at": plan.departure_at.isoformat(),
                    "ended_at": (plan.departure_at + timedelta(seconds=20)).isoformat(),
                    "coordinates": [65.54, 57.15],
                    "visit_id": None,
                }
            ],
        },
        "detected_events": [
            {
                "run_id": "r1",
                "run_trip_id": "rt1",
                "bus_id": "b1",
                "trip_id": plan.trip_id,
                "route_id": plan.route_id,
                "direction_id": plan.direction_id,
                "plan_version": plan.plan_version,
                "event_id": "ep-1",
                "kind": "deviation",
                "started_at": plan.departure_at.isoformat(),
                "ended_at": (plan.departure_at + timedelta(seconds=20)).isoformat(),
                "coordinates": [65.54, 57.15],
                "visit_id": None,
            }
        ],
    }
    comp_in_schema = ComparisonInputSchema.model_validate(comp_payload)
    comp_domain = to_domain_comparison_input(comp_in_schema)
    comp_result = service.compare(comp_domain)
    comp_out_schema = comparison_to_schema(comp_result)
    assert comp_out_schema.available is True
    assert comp_out_schema.observed is not None
    assert comp_out_schema.observed.verdict == "fail"
    assert comp_out_schema.reference is not None
    assert comp_out_schema.reference.verdict == "pass"
    assert len(comp_out_schema.matches) == 1
    assert comp_out_schema.matches[0].status == "matched"


def test_m6_decision_input_validation_invariants() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    stops = _all_confirmed_stops(plan)
    route_ctrl = RouteControlResult("r1", "rt1", (), (), ())
    service = TripVerdictService()

    base_input = DecisionInput("r1", "rt1", rules, route_ctrl, stops, plan)

    with pytest.raises(DomainValidationError) as exc_id:
        service.decide(replace(base_input, run_id="  "))
    assert exc_id.value.code == "invalid_decision_input"

    for bad_rules in (
        replace(rules, min_confirmed_fraction=-0.1),
        replace(rules, min_confirmed_fraction=1.1),
        replace(rules, match_tolerance_s=-1.0),
        replace(rules, route_tolerance_m=0.0),
        replace(rules, max_gps_gap_s=float("inf")),
    ):
        with pytest.raises(DomainValidationError) as exc_r:
            decide_trip(bad_rules, RouteResult((), ()), stops)
        assert exc_r.value.code == "invalid_rules"

    with pytest.raises(DomainValidationError) as exc_mt:
        match_events((), (), -5.0)
    assert exc_mt.value.code == "invalid_rules"

    with pytest.raises(DomainValidationError) as exc_route_mismatch:
        service.decide(
            replace(base_input, route=RouteControlResult("other", "rt1", (), (), ()))
        )
    assert exc_route_mismatch.value.code == "route_result_trip_mismatch"

    with pytest.raises(DomainValidationError) as exc_stops_mismatch:
        service.decide(
            replace(
                base_input,
                stops=replace(stops, visits=stops.visits[:-1]),
            )
        )
    assert exc_stops_mismatch.value.code == "stops_plan_mismatch"

    pending_visits = list(stops.visits)
    pending_visits[0] = replace(pending_visits[0], status="pending")
    with pytest.raises(DomainValidationError) as exc_pending:
        service.decide(
            replace(base_input, stops=replace(stops, visits=tuple(pending_visits)))
        )
    assert exc_pending.value.code == "incomplete_stop_control"


def test_m6_comparison_truth_and_event_validation_invariants() -> None:
    plan = _build_loop_plan()
    rules = _default_rules()
    stops = _all_confirmed_stops(plan)
    route_ctrl = RouteControlResult("r1", "rt1", (), (), ())
    service = TripVerdictService()
    base_input = DecisionInput("r1", "rt1", rules, route_ctrl, stops, plan)

    t0 = plan.departure_at
    valid_truth = GroundTruth(
        run_id="r1",
        run_trip_id="rt1",
        actual_start=t0,
        actual_end=t0 + timedelta(minutes=25),
        path=(ActualPosition(t0, plan.visits[0].coordinates),),
        visits=(),
        events=(),
    )

    with pytest.raises(DomainValidationError) as exc_gt_mismatch:
        service.compare(
            ComparisonInput(base_input, replace(valid_truth, run_trip_id="wrong"), ())
        )
    assert exc_gt_mismatch.value.code == "ground_truth_trip_mismatch"

    with pytest.raises(DomainValidationError) as exc_gt_bounds:
        service.compare(
            ComparisonInput(
                base_input,
                replace(valid_truth, actual_end=t0 - timedelta(seconds=1)),
                (),
            )
        )
    assert exc_gt_bounds.value.code == "invalid_ground_truth"

    ref_ev = ReferenceEvent(
        run_id="r1",
        run_trip_id="rt1",
        bus_id="b1",
        trip_id=plan.trip_id,
        route_id=plan.route_id,
        direction_id=plan.direction_id,
        plan_version=plan.plan_version,
        event_id="dup-ref",
        scenario_id="s1",
        kind="detour",
        started_at=t0,
        ended_at=t0 + timedelta(seconds=10),
        coordinates=(65.53, 57.15),
        visit_id=None,
    )
    with pytest.raises(DomainValidationError) as exc_dup_ref:
        service.compare(
            ComparisonInput(
                base_input, replace(valid_truth, events=(ref_ev, ref_ev)), ()
            )
        )
    assert exc_dup_ref.value.code == "duplicate_reference_event_id"

    with pytest.raises(DomainValidationError) as exc_ref_trip:
        service.compare(
            ComparisonInput(
                base_input,
                replace(valid_truth, events=(replace(ref_ev, run_id="other"),)),
                (),
            )
        )
    assert exc_ref_trip.value.code == "reference_event_trip_mismatch"

    with pytest.raises(DomainValidationError) as exc_ref_interval:
        service.compare(
            ComparisonInput(
                base_input,
                replace(
                    valid_truth,
                    events=(replace(ref_ev, ended_at=t0 - timedelta(seconds=5)),),
                ),
                (),
            )
        )
    assert exc_ref_interval.value.code == "invalid_event_interval"

    assignment = RecordedAssignment("r1", "rt1", "b1", plan)
    det_ev = _det_event(
        assignment, "dup-det", "deviation", t0, t0 + timedelta(seconds=10)
    )
    with pytest.raises(DomainValidationError) as exc_dup_det:
        service.compare(ComparisonInput(base_input, valid_truth, (det_ev, det_ev)))
    assert exc_dup_det.value.code == "duplicate_detected_event_id"

    foreign_assignment = RecordedAssignment("other", "rt1", "b1", plan)
    with pytest.raises(DomainValidationError) as exc_det_trip:
        service.compare(
            ComparisonInput(
                base_input,
                valid_truth,
                (_det_event(foreign_assignment, "d1", "deviation", t0),),
            )
        )
    assert exc_det_trip.value.code == "detected_event_trip_mismatch"

    with pytest.raises(DomainValidationError) as exc_det_interval:
        service.compare(
            ComparisonInput(
                base_input,
                valid_truth,
                (
                    _det_event(
                        assignment,
                        "d1",
                        "deviation",
                        t0,
                        t0 - timedelta(seconds=5),
                    ),
                ),
            )
        )
    assert exc_det_interval.value.code == "invalid_event_interval"

    # Direct match_events ignores candidate from a different trip assignment
    assert match_events(
        (_ref_event(assignment, "r-1", "detour", t0, t0 + timedelta(seconds=10)),),
        (
            _det_event(
                foreign_assignment, "d-1", "deviation", t0, t0 + timedelta(seconds=10)
            ),
        ),
        match_tolerance_s=15.0,
    ) == (
        Match("missed", "r-1", None),
        Match("false_positive", None, "d-1"),
    )

    # Empty plan visits with min_confirmed_fraction=0.0 passes cleanly
    empty_stops = StopResult(
        visits=(), confirmed_count=0, planned_count=0, confirmed_fraction=0.0
    )
    assert decide_trip(
        _default_rules(min_confirmed_fraction=0.0),
        RouteResult((), ()),
        empty_stops,
    ) == Decision("pass", ())

    # Direct compare_trip sorts events and extracts unconfirmed visits
    direct_comp = compare_trip(
        assignment,
        rules,
        ComparisonSource(
            observed=Decision("pass", ()),
            reference=Decision("pass", ()),
            reference_events=(),
            detected_events=(),
            visits=stops.visits,
        ),
        available=True,
    )
    assert direct_comp.missing_observation_visit_ids == ()
