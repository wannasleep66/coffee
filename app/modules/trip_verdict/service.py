from app.modules.runs.domain import Decision, Reason, RouteResult, Rules, StopResult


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
