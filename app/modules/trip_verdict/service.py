from dataclasses import dataclass

from app.modules.runs.domain import (
    Comparison,
    Decision,
    DetectedEvent,
    EventKind,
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


@dataclass(frozen=True)
class ComparisonSource:
    observed: Decision | None
    reference: Decision | None
    reference_events: tuple[RecordedReferenceEvent, ...]
    detected_events: tuple[DetectedEvent, ...]
    visits: tuple[VisitResult, ...]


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
    if ref.kind in _VISIT_EVENT_KINDS and det.visit_id != ref.visit_id:
        return False
    ref_start = ref.started_at.timestamp()
    ref_end = (ref.ended_at or ref.started_at).timestamp()
    det_start = det.started_at.timestamp()
    det_end_s = det.ended_at.timestamp() if det.ended_at is not None else float("inf")
    return (
        _interval_distance_s(ref_start, ref_end, det_start, det_end_s)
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
    return Comparison(
        assignment=assignment,
        available=True,
        observed=source.observed,
        reference=source.reference,
        reference_events=source.reference_events,
        detected_events=source.detected_events,
        matches=match_events(
            source.reference_events, source.detected_events, rules.match_tolerance_s
        ),
        missing_observation_visit_ids=missing_visits,
    )


def decide_trip(rules: Rules, route: RouteResult, stops: StopResult) -> Decision:
    reasons: list[Reason] = []
    if stops.confirmed_fraction < rules.min_confirmed_fraction:
        reasons.append(
            Reason(
                "min_confirmed_fraction",
                required=rules.min_confirmed_fraction,
                actual=stops.confirmed_fraction,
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
        if visit.schedule_status in {"early", "late"}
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
