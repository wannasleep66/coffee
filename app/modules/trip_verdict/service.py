from datetime import datetime
from math import isfinite

from app.core.errors import DomainValidationError
from app.modules.route_deviations.control import analyse_reference_route
from app.modules.runs.domain import (
    Comparison,
    Decision,
    DetectedEvent,
    Episode,
    EventKind,
    Match,
    Observation,
    Reason,
    RecordedAssignment,
    RecordedReferenceEvent,
    ReferenceEventKind,
    RouteResult,
    Rules,
    StopResult,
)
from app.modules.stop_control.control import analyse_reference_stops
from app.modules.trip_plans.domain import ResolvedTripPlan
from app.modules.trip_verdict.domain import (
    ComparisonInput,
    ComparisonSource,
    DecisionInput,
    GroundTruth,
)

_SCORED_PAIRS: dict[ReferenceEventKind, EventKind] = {
    "detour": "deviation",
    "gps_loss": "gps_gap",
    "missed_stop": "missed_stop",
    "early": "early",
    "late": "late",
}
_VISIT_EVENT_KINDS: frozenset[ReferenceEventKind] = frozenset(
    {"missed_stop", "early", "late"}
)


def _validate_rules(rules: Rules) -> None:
    finite_checks = (
        isfinite(rules.route_tolerance_m),
        isfinite(rules.stop_radius_m),
        isfinite(rules.max_gps_gap_s),
        isfinite(rules.early_tolerance_s),
        isfinite(rules.late_tolerance_s),
        isfinite(rules.min_confirmed_fraction),
        isfinite(rules.match_tolerance_s),
    )
    if (
        not all(finite_checks)
        or rules.route_tolerance_m <= 0
        or rules.stop_radius_m <= 0
        or rules.max_gps_gap_s <= 0
        or rules.early_tolerance_s < 0
        or rules.late_tolerance_s < 0
        or not (0.0 <= rules.min_confirmed_fraction <= 1.0)
        or rules.match_tolerance_s < 0
    ):
        code = "invalid_rules"
        raise DomainValidationError(code)


def _validate_decision_input(decision_input: DecisionInput) -> None:
    if not decision_input.run_id.strip() or not decision_input.run_trip_id.strip():
        code = "invalid_decision_input"
        raise DomainValidationError(code)
    _validate_rules(decision_input.rules)
    if (
        decision_input.route.run_id != decision_input.run_id
        or decision_input.route.run_trip_id != decision_input.run_trip_id
    ):
        code = "route_result_trip_mismatch"
        raise DomainValidationError(code)

    plan_visit_ids = [visit.visit_id for visit in decision_input.plan.visits]
    stop_visit_ids = [visit.visit_id for visit in decision_input.stops.visits]
    if stop_visit_ids != plan_visit_ids:
        code = "stops_plan_mismatch"
        raise DomainValidationError(code)
    if any(visit.status == "pending" for visit in decision_input.stops.visits):
        code = "incomplete_stop_control"
        raise DomainValidationError(code)


def _interval_distance_s(
    ref_start: float,
    ref_end: float,
    det_start: float,
    det_end: float,
) -> float:
    if ref_end < det_start:
        return det_start - ref_end
    if det_end < ref_start:
        return ref_start - det_end
    return 0.0


def _is_candidate_match(
    ref: RecordedReferenceEvent,
    det: DetectedEvent,
    expected_kind: EventKind,
    used_detected_ids: set[str],
    match_tolerance_s: float,
) -> bool:
    if det.event_id in used_detected_ids or det.kind != expected_kind:
        return False
    if (
        det.assignment.run_id != ref.assignment.run_id
        or det.assignment.run_trip_id != ref.assignment.run_trip_id
    ):
        return False
    if ref.kind in _VISIT_EVENT_KINDS and det.visit_id != ref.visit_id:
        return False
    ref_start = ref.started_at.timestamp()
    ref_end = ref.ended_at
    if ref_end is None and ref.kind in _VISIT_EVENT_KINDS:
        ref_end = ref.started_at
    ref_end_s = ref_end.timestamp() if ref_end is not None else float("inf")
    ref_end_s = max(ref_end_s, ref_start)
    det_start = det.started_at.timestamp()
    det_end = det.ended_at
    if det_end is None and ref.kind in _VISIT_EVENT_KINDS:
        det_end = det.started_at
    det_end_s = det_end.timestamp() if det_end is not None else float("inf")
    det_end_s = max(det_end_s, det_start)
    return (
        _interval_distance_s(ref_start, ref_end_s, det_start, det_end_s)
        <= match_tolerance_s
    )


def _select_best_detected(
    ref: RecordedReferenceEvent,
    sorted_dets: list[DetectedEvent],
    expected_kind: EventKind,
    used_detected_ids: set[str],
    match_tolerance_s: float,
) -> DetectedEvent | None:
    ref_start = ref.started_at.timestamp()
    candidates = [
        det
        for det in sorted_dets
        if _is_candidate_match(
            ref, det, expected_kind, used_detected_ids, match_tolerance_s
        )
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda det: (abs(det.started_at.timestamp() - ref_start), det.event_id),
    )


def match_events(
    reference_events: tuple[RecordedReferenceEvent, ...],
    detected_events: tuple[DetectedEvent, ...],
    match_tolerance_s: float,
) -> tuple[Match, ...]:
    if not isfinite(match_tolerance_s) or match_tolerance_s < 0:
        code = "invalid_rules"
        raise DomainValidationError(code)
    sorted_refs = sorted(
        reference_events,
        key=lambda event: (event.started_at, event.event_id),
    )
    sorted_dets = sorted(
        detected_events,
        key=lambda event: (event.started_at, event.event_id),
    )
    used_detected_ids: set[str] = set()
    matches: list[Match] = []

    for ref in sorted_refs:
        expected_kind = _SCORED_PAIRS.get(ref.kind)
        if expected_kind is None:
            matches.append(Match("unscored", ref.event_id, None))
            continue

        best = _select_best_detected(
            ref, sorted_dets, expected_kind, used_detected_ids, match_tolerance_s
        )
        if best is not None:
            used_detected_ids.add(best.event_id)
            matches.append(Match("matched", ref.event_id, best.event_id))
        else:
            matches.append(Match("missed", ref.event_id, None))

    matches.extend(
        Match("false_positive", None, det.event_id)
        for det in sorted_dets
        if det.event_id not in used_detected_ids
    )
    return tuple(matches)


def compare_trip(
    assignment: RecordedAssignment,
    rules: Rules,
    source: ComparisonSource,
    *,
    available: bool,
) -> Comparison:
    _validate_rules(rules)
    if not available:
        return Comparison(
            assignment=assignment,
            available=False,
            observed=source.observed,
            reference=None,
            reference_events=(),
            detected_events=(),
            matches=(),
            missing_observation_visit_ids=(),
        )
    missing_visits = tuple(
        visit.visit_id for visit in source.visits if visit.status == "unconfirmed"
    )
    sorted_refs = tuple(
        sorted(
            source.reference_events,
            key=lambda event: (event.started_at, event.event_id),
        )
    )
    sorted_dets = tuple(
        sorted(
            source.detected_events,
            key=lambda event: (event.started_at, event.event_id),
        )
    )
    return Comparison(
        assignment=assignment,
        available=True,
        observed=source.observed,
        reference=source.reference,
        reference_events=sorted_refs,
        detected_events=sorted_dets,
        matches=match_events(sorted_refs, sorted_dets, rules.match_tolerance_s),
        missing_observation_visit_ids=missing_visits,
        reference_episodes=source.reference_episodes,
    )


def decide_trip(rules: Rules, route: RouteResult, stops: StopResult) -> Decision:
    _validate_rules(rules)
    reasons: list[Reason] = []
    planned_count = len(stops.visits)
    confirmed_count = sum(visit.status == "confirmed" for visit in stops.visits)
    actual_fraction = (
        confirmed_count / planned_count if planned_count else stops.confirmed_fraction
    )
    if actual_fraction < rules.min_confirmed_fraction:
        reasons.append(
            Reason(
                "min_confirmed_fraction",
                required=rules.min_confirmed_fraction,
                actual=actual_fraction,
                visit_ids=tuple(
                    visit.visit_id
                    for visit in stops.visits
                    if visit.status != "confirmed"
                ),
            )
        )
    if rules.fail_on_deviation and route.episodes:
        reasons.append(
            Reason(
                "fail_on_deviation",
                required=False,
                actual=True,
                event_ids=tuple(episode.event_id for episode in route.episodes),
            )
        )
    violations = tuple(
        visit.visit_id
        for visit in stops.visits
        if visit.status == "confirmed" and visit.schedule_status in {"early", "late"}
    )
    if rules.fail_on_schedule_violation and violations:
        reasons.append(
            Reason(
                "fail_on_schedule_violation",
                required=False,
                actual=True,
                visit_ids=violations,
            )
        )
    return Decision("fail" if reasons else "pass", tuple(reasons))


def evaluate_reference(
    plan: ResolvedTripPlan,
    rules: Rules,
    observations: tuple[Observation, ...],
    visits: dict[str, datetime],
) -> tuple[Decision, tuple[Episode, ...]]:
    route = analyse_reference_route(plan, observations, rules)
    stops = analyse_reference_stops(plan, visits, rules)
    return decide_trip(rules, route, stops), route.episodes


def _decide_from_ground_truth(
    control: DecisionInput,
    truth: GroundTruth,
) -> tuple[Decision, tuple[Episode, ...]]:
    reference_observations = tuple(
        Observation(
            observed_at=pos.at,
            coordinates=pos.coordinates,
            speed_mps=0.0,
            heading_deg=None,
        )
        for pos in truth.path
    )
    actual_visits = {
        visit.visit_id: visit.actual_at
        for visit in truth.visits
        if visit.actual_at is not None
    }
    return evaluate_reference(
        control.plan, control.rules, reference_observations, actual_visits
    )


def _validate_reference_events(
    control: DecisionInput,
    truth: GroundTruth,
) -> None:
    ref_ids = [ev.event_id for ev in truth.events]
    if len(set(ref_ids)) != len(ref_ids):
        code = "duplicate_reference_event_id"
        raise DomainValidationError(code)
    for ev in truth.events:
        if ev.run_id != control.run_id or ev.run_trip_id != control.run_trip_id:
            code = "reference_event_trip_mismatch"
            raise DomainValidationError(code)
        if ev.ended_at is not None and ev.ended_at < ev.started_at:
            code = "invalid_event_interval"
            raise DomainValidationError(code)


def _validate_detected_events(
    control: DecisionInput,
    detected_events: tuple[DetectedEvent, ...],
) -> None:
    det_ids = [ev.event_id for ev in detected_events]
    if len(set(det_ids)) != len(det_ids):
        code = "duplicate_detected_event_id"
        raise DomainValidationError(code)
    for det_ev in detected_events:
        if (
            det_ev.assignment.run_id != control.run_id
            or det_ev.assignment.run_trip_id != control.run_trip_id
        ):
            code = "detected_event_trip_mismatch"
            raise DomainValidationError(code)
        if det_ev.ended_at is not None and det_ev.ended_at < det_ev.started_at:
            code = "invalid_event_interval"
            raise DomainValidationError(code)


def _validate_comparison_truth(
    control: DecisionInput,
    truth: GroundTruth,
    detected_events: tuple[DetectedEvent, ...],
) -> None:
    if truth.run_id != control.run_id or truth.run_trip_id != control.run_trip_id:
        code = "ground_truth_trip_mismatch"
        raise DomainValidationError(code)
    if truth.actual_end < truth.actual_start:
        code = "invalid_ground_truth"
        raise DomainValidationError(code)
    _validate_reference_events(control, truth)
    _validate_detected_events(control, detected_events)


class TripVerdictService:
    def decide(self, decision_input: DecisionInput) -> Decision:
        _validate_decision_input(decision_input)
        return decide_trip(
            decision_input.rules,
            decision_input.to_route_result(),
            decision_input.stops,
        )

    def compare(self, comparison_input: ComparisonInput) -> Comparison:
        control = comparison_input.control
        observed = self.decide(control)
        truth = comparison_input.truth
        bus_id = "b1"
        if truth is not None and truth.events:
            bus_id = truth.events[0].bus_id
        elif comparison_input.detected_events:
            bus_id = comparison_input.detected_events[0].assignment.bus_id

        assignment = RecordedAssignment(
            run_id=control.run_id,
            run_trip_id=control.run_trip_id,
            bus_id=bus_id,
            plan=control.plan,
        )
        if truth is None:
            return compare_trip(
                assignment=assignment,
                rules=control.rules,
                source=ComparisonSource(
                    observed=observed,
                    reference=None,
                    reference_events=(),
                    detected_events=(),
                    visits=control.stops.visits,
                ),
                available=False,
            )

        _validate_comparison_truth(control, truth, comparison_input.detected_events)
        reference_decision, reference_episodes = _decide_from_ground_truth(
            control, truth
        )
        recorded_refs = tuple(
            RecordedReferenceEvent(
                assignment=RecordedAssignment(
                    run_id=ev.run_id,
                    run_trip_id=ev.run_trip_id,
                    bus_id=ev.bus_id,
                    plan=control.plan,
                ),
                event_id=ev.event_id,
                scenario_id=ev.scenario_id,
                kind=ev.kind,
                started_at=ev.started_at,
                ended_at=ev.ended_at,
                coordinates=ev.coordinates,
                visit_id=ev.visit_id,
            )
            for ev in truth.events
        )
        return compare_trip(
            assignment=assignment,
            rules=control.rules,
            source=ComparisonSource(
                observed=observed,
                reference=reference_decision,
                reference_events=recorded_refs,
                detected_events=comparison_input.detected_events,
                visits=control.stops.visits,
                reference_episodes=reference_episodes,
            ),
            available=True,
        )


__all__ = [
    "ComparisonInput",
    "ComparisonSource",
    "DecisionInput",
    "TripVerdictService",
    "compare_trip",
    "decide_trip",
    "match_events",
]
