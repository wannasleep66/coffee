from dataclasses import dataclass

from app.modules.route_deviations.domain import RouteControlResult
from app.modules.runs.domain import (
    Comparison,
    Decision,
    DetectedEvent,
    Episode,
    EventKind,
    FailureRule,
    Match,
    MatchStatus,
    Outcome,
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
from app.modules.trip_plans.domain import ResolvedTripPlan


@dataclass(frozen=True)
class ComparisonSource:
    observed: Decision | None
    reference: Decision | None
    reference_events: tuple[RecordedReferenceEvent, ...]
    detected_events: tuple[DetectedEvent, ...]
    visits: tuple[VisitResult, ...]
    reference_episodes: tuple[Episode, ...] = ()


@dataclass(frozen=True)
class DecisionInput:
    run_id: str
    run_trip_id: str
    rules: Rules
    route: RouteControlResult
    stops: StopResult
    plan: ResolvedTripPlan

    def to_route_result(self) -> RouteResult:
        return RouteResult(
            distances=self.route.distances,
            episodes=self.route.episodes,
            gaps=self.route.gaps,
        )


@dataclass(frozen=True)
class ComparisonInput:
    control: DecisionInput
    truth: GroundTruth | None
    detected_events: tuple[DetectedEvent, ...]


__all__ = [
    "ActualPosition",
    "ActualVisit",
    "Comparison",
    "ComparisonInput",
    "ComparisonSource",
    "Decision",
    "DecisionInput",
    "DetectedEvent",
    "EventKind",
    "FailureRule",
    "GroundTruth",
    "Match",
    "MatchStatus",
    "Outcome",
    "Reason",
    "RecordedAssignment",
    "RecordedReferenceEvent",
    "ReferenceEvent",
    "ReferenceEventKind",
    "ResolvedTripPlan",
    "RouteControlResult",
    "RouteResult",
    "Rules",
    "StopResult",
    "VisitResult",
]
