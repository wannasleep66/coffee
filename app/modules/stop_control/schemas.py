from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.runs.domain import Rules
from app.modules.runs.live_schemas import GpsPointSchema
from app.modules.runs.schemas import (
    Id,
    RulesSchema,
    StopResultSchema,
    VisitResultSchema,
)
from app.modules.stop_control.domain import (
    ControlStart,
    GpsPoint,
    StopControlFinished,
    TripFinished,
    VisitUpdate,
)
from app.modules.trip_plans.domain import (
    LineStringGeometry,
    PlannedStopVisit,
    ResolvedTripPlan,
    StopPoint,
)
from app.modules.trip_plans.schemas import ResolvedTripPlanSchema


class ControlStartSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    plan: ResolvedTripPlanSchema
    rules: RulesSchema


class TripFinishedSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    finished_at: AwareDatetime
    last_seq: int = Field(ge=0)


class VisitUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    visit: VisitResultSchema

    @classmethod
    def from_domain(cls, update: VisitUpdate) -> "VisitUpdateSchema":
        return cls(
            run_id=update.run_id,
            run_trip_id=update.run_trip_id,
            visit=VisitResultSchema.model_validate(update.visit, from_attributes=True),
        )


class StopControlFinishedSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    stops: StopResultSchema

    @classmethod
    def from_domain(cls, result: StopControlFinished) -> "StopControlFinishedSchema":
        return cls(
            run_id=result.run_id,
            run_trip_id=result.run_trip_id,
            stops=StopResultSchema.model_validate(result.stops, from_attributes=True),
        )


def to_domain_control_start(schema: ControlStartSchema) -> ControlStart:
    plan_s = schema.plan
    plan = ResolvedTripPlan(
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
    rules = Rules(**schema.rules.model_dump())
    return ControlStart(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        plan=plan,
        rules=rules,
    )


def to_domain_gps_point(schema: GpsPointSchema) -> GpsPoint:
    return GpsPoint(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        bus_id=schema.bus_id,
        seq=schema.seq,
        observed_at=schema.observed_at,
        coordinates=schema.coordinates,
        speed_mps=schema.speed_mps,
        heading_deg=schema.heading_deg,
    )


def to_domain_trip_finished(schema: TripFinishedSchema) -> TripFinished:
    return TripFinished(
        run_id=schema.run_id,
        run_trip_id=schema.run_trip_id,
        finished_at=schema.finished_at,
        last_seq=schema.last_seq,
    )


__all__ = [
    "ControlStartSchema",
    "GpsPointSchema",
    "StopControlFinishedSchema",
    "StopResultSchema",
    "TripFinishedSchema",
    "VisitResultSchema",
    "VisitUpdateSchema",
    "to_domain_control_start",
    "to_domain_gps_point",
    "to_domain_trip_finished",
]
