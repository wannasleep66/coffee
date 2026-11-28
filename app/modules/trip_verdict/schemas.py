from pydantic import BaseModel, ConfigDict, Field

from app.modules.route_deviations.domain import RouteControlResult
from app.modules.route_deviations.schemas import RouteResultSchema
from app.modules.runs.domain import (
    Comparison,
    Decision,
    DetectedEvent,
    DistanceSample,
    Episode,
    Gap,
    RecordedAssignment,
    RecordedReferenceEvent,
    Rules,
    StopResult,
    VisitResult,
)
from app.modules.runs.schemas import (
    ComparisonSchema,
    DecisionSchema,
    DetectedEventItemSchema,
    EpisodeSchema,
    Id,
    MatchSchema,
    ReasonSchema,
    RecordedAssignmentSchema,
    ReferenceEventSchema,
    RulesSchema,
    StopResultSchema,
)
from app.modules.simulator.domain import (
    ActualPosition,
    ActualVisit,
    GroundTruth,
    ReferenceEvent,
)
from app.modules.simulator.schemas import GroundTruthSchema
from app.modules.trip_plans.domain import (
    LineStringGeometry,
    PlannedStopVisit,
    ResolvedTripPlan,
    StopPoint,
)
from app.modules.trip_plans.schemas import ResolvedTripPlanSchema
from app.modules.trip_verdict.domain import ComparisonInput, DecisionInput


def _to_domain_plan(plan_s: ResolvedTripPlanSchema) -> ResolvedTripPlan:
    return ResolvedTripPlan(
        trip_id=plan_s.trip_id,
        route_id=plan_s.route_id,
        direction_id=plan_s.direction_id,
        plan_version=plan_s.plan_version,
        timezone=plan_s.timezone,
        departure_at=plan_s.departure_at,
        geometry=LineStringGeometry(coordinates=tuple(plan_s.geometry.coordinates)),
        stops=tuple(
            StopPoint(stop_id=s.stop_id, name=s.name, coordinates=s.coordinates)
            for s in plan_s.stops
        ),
        visits=tuple(
            PlannedStopVisit(
                position=v.position,
                visit_id=v.visit_id,
                stop_id=v.stop_id,
                stop_name=v.stop_name,
                coordinates=v.coordinates,
                event=v.event,
                planned_at=v.planned_at,
                source=v.source,
            )
            for v in plan_s.visits
        ),
    )


def _to_domain_route_result(schema: RouteResultSchema) -> RouteControlResult:
    return RouteControlResult(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        distances=tuple(
            DistanceSample(
                at=sample.at,
                coordinates=sample.coordinates,
                distance_m=sample.distance_m,
                quality=sample.quality,
            )
            for sample in schema.distances
        ),
        gaps=tuple(
            Gap(
                from_at=gap.from_at,
                to_at=gap.to_at,
                from_visit_id=gap.from_visit_id,
                to_visit_id=gap.to_visit_id,
            )
            for gap in schema.gaps
        ),
        episodes=tuple(
            Episode(
                event_id=ep.event_id,
                from_visit_id=ep.from_visit_id,
                to_visit_id=ep.to_visit_id,
                started_at=ep.started_at,
                ended_at=ep.ended_at,
                duration_s=ep.duration_s,
                max_distance_m=ep.max_distance_m,
                exit_coordinates=ep.exit_coordinates,
                return_coordinates=ep.return_coordinates,
                end_reason=ep.end_reason,
            )
            for ep in schema.episodes
        ),
    )


def _to_domain_stop_result(schema: StopResultSchema) -> StopResult:
    return StopResult(
        visits=tuple(
            VisitResult(
                visit_id=v.visit_id,
                stop_id=v.stop_id,
                planned_at=v.planned_at,
                status=v.status,
                observed_at=v.observed_at,
                delta_s=v.delta_s,
                schedule_status=v.schedule_status,
            )
            for v in schema.visits
        ),
        confirmed_count=schema.confirmed_count,
        planned_count=schema.planned_count,
        confirmed_fraction=schema.confirmed_fraction,
    )


def _to_domain_ground_truth(schema: GroundTruthSchema) -> GroundTruth:
    return GroundTruth(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        actual_start=schema.actual_start,
        actual_end=schema.actual_end,
        path=tuple(
            ActualPosition(at=pos.at, coordinates=pos.coordinates)
            for pos in schema.path
        ),
        visits=tuple(
            ActualVisit(visit_id=v.visit_id, actual_at=v.actual_at)
            for v in schema.visits
        ),
        events=tuple(
            ReferenceEvent(
                run_id=ev.run_id,
                run_trip_id=ev.run_trip_id,
                bus_id=ev.bus_id,
                trip_id=ev.trip_id,
                route_id=ev.route_id,
                direction_id=ev.direction_id,
                plan_version=ev.plan_version,
                event_id=ev.event_id,
                scenario_id=ev.scenario_id,
                kind=ev.kind,
                started_at=ev.started_at,
                ended_at=ev.ended_at,
                coordinates=ev.coordinates,
                visit_id=ev.visit_id,
            )
            for ev in schema.events
        ),
    )


class DecisionInputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    rules: RulesSchema
    route: RouteResultSchema
    stops: StopResultSchema
    plan: ResolvedTripPlanSchema


class ComparisonInputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    control: DecisionInputSchema
    truth: GroundTruthSchema | None = None
    detected_events: list[DetectedEventItemSchema]


def to_domain_decision_input(schema: DecisionInputSchema) -> DecisionInput:
    return DecisionInput(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        rules=Rules(**schema.rules.model_dump()),
        route=_to_domain_route_result(schema.route),
        stops=_to_domain_stop_result(schema.stops),
        plan=_to_domain_plan(schema.plan),
    )


def to_domain_comparison_input(schema: ComparisonInputSchema) -> ComparisonInput:
    control = to_domain_decision_input(schema.control)
    truth = _to_domain_ground_truth(schema.truth) if schema.truth is not None else None
    detected_events = tuple(
        DetectedEvent(
            assignment=RecordedAssignment(
                run_id=ev.run_id,
                run_trip_id=ev.run_trip_id,
                bus_id=ev.bus_id,
                plan=control.plan,
            ),
            event_id=ev.event_id,
            kind=ev.kind,
            started_at=ev.started_at,
            ended_at=ev.ended_at,
            coordinates=ev.coordinates,
            visit_id=ev.visit_id,
        )
        for ev in schema.detected_events
    )
    return ComparisonInput(
        control=control,
        truth=truth,
        detected_events=detected_events,
    )


def _recorded_assignment_schema(
    assignment: RecordedAssignment,
) -> RecordedAssignmentSchema:
    plan = assignment.plan
    return RecordedAssignmentSchema(
        run_id=assignment.run_id,
        run_trip_id=assignment.run_trip_id,
        bus_id=assignment.bus_id,
        trip_id=plan.trip_id,
        route_id=plan.route_id,
        direction_id=plan.direction_id,
        plan_version=plan.plan_version,
    )


def _reference_event_schema(event: RecordedReferenceEvent) -> ReferenceEventSchema:
    return ReferenceEventSchema(
        **_recorded_assignment_schema(event.assignment).model_dump(),
        event_id=event.event_id,
        scenario_id=event.scenario_id,
        kind=event.kind,
        started_at=event.started_at,
        ended_at=event.ended_at,
        coordinates=event.coordinates,
        visit_id=event.visit_id,
    )


def _detected_event_schema(event: DetectedEvent) -> DetectedEventItemSchema:
    return DetectedEventItemSchema(
        **_recorded_assignment_schema(event.assignment).model_dump(),
        event_id=event.event_id,
        kind=event.kind,
        started_at=event.started_at,
        ended_at=event.ended_at,
        coordinates=event.coordinates,
        visit_id=event.visit_id,
    )


def decision_to_schema(decision: Decision) -> DecisionSchema:
    return DecisionSchema(
        verdict=decision.verdict,
        reasons=[
            ReasonSchema(
                rule=reason.rule,
                required=reason.required,
                actual=reason.actual,
                visit_ids=list(reason.visit_ids),
                event_ids=list(reason.event_ids),
            )
            for reason in decision.reasons
        ],
    )


def comparison_to_schema(comparison: Comparison) -> ComparisonSchema:
    return ComparisonSchema(
        run_id=comparison.assignment.run_id,
        run_trip_id=comparison.assignment.run_trip_id,
        available=comparison.available,
        observed=(
            decision_to_schema(comparison.observed)
            if comparison.observed is not None
            else None
        ),
        reference=(
            decision_to_schema(comparison.reference)
            if comparison.reference is not None
            else None
        ),
        reference_events=[
            _reference_event_schema(ev) for ev in comparison.reference_events
        ],
        detected_events=[
            _detected_event_schema(ev) for ev in comparison.detected_events
        ],
        matches=[
            MatchSchema(
                status=match.status,
                reference_id=match.reference_id,
                detected_id=match.detected_id,
            )
            for match in comparison.matches
        ],
        missing_observation_visit_ids=list(comparison.missing_observation_visit_ids),
        reference_episodes=[
            EpisodeSchema.model_validate(episode, from_attributes=True)
            for episode in comparison.reference_episodes
        ],
    )


__all__ = [
    "ComparisonInputSchema",
    "ComparisonSchema",
    "DecisionInputSchema",
    "DecisionSchema",
    "MatchSchema",
    "ReasonSchema",
    "comparison_to_schema",
    "decision_to_schema",
    "to_domain_comparison_input",
    "to_domain_decision_input",
]
