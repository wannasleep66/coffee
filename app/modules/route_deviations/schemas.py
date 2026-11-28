from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.route_deviations.domain import (
    ControlStart,
    GpsPoint,
    RouteControlResult,
    RouteUpdate,
    TripFinished,
)
from app.modules.runs.domain import Episode, Gap, Rules
from app.modules.runs.live_schemas import GpsPointSchema
from app.modules.runs.schemas import (
    DistanceSampleSchema,
    EpisodeSchema,
    GapSchema,
    Id,
    RulesSchema,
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


class RouteUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    change: EpisodeSchema | GapSchema | DistanceSampleSchema

    @classmethod
    def from_domain(cls, update: RouteUpdate) -> "RouteUpdateSchema":
        if isinstance(update.change, Episode):
            change: EpisodeSchema | GapSchema | DistanceSampleSchema = (
                EpisodeSchema.model_validate(update.change, from_attributes=True)
            )
        elif isinstance(update.change, Gap):
            change = GapSchema.model_validate(update.change, from_attributes=True)
        else:
            change = DistanceSampleSchema.model_validate(
                update.change, from_attributes=True
            )
        return cls(
            run_id=update.run_id,
            run_trip_id=update.run_trip_id,
            change=change,
        )


class RouteResultSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    run_id: Id = Field(min_length=1)
    run_trip_id: Id = Field(min_length=1)
    distances: list[DistanceSampleSchema]
    gaps: list[GapSchema]
    episodes: list[EpisodeSchema]

    @classmethod
    def from_domain(cls, result: RouteControlResult) -> "RouteResultSchema":
        return cls(
            run_id=result.run_id,
            run_trip_id=result.run_trip_id,
            distances=[
                DistanceSampleSchema.model_validate(sample, from_attributes=True)
                for sample in result.distances
            ],
            gaps=[
                GapSchema.model_validate(gap, from_attributes=True)
                for gap in result.gaps
            ],
            episodes=[
                EpisodeSchema.model_validate(ep, from_attributes=True)
                for ep in result.episodes
            ],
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
    "DistanceSampleSchema",
    "EpisodeSchema",
    "GapSchema",
    "GpsPointSchema",
    "RouteResultSchema",
    "RouteUpdateSchema",
    "TripFinishedSchema",
    "to_domain_control_start",
    "to_domain_gps_point",
    "to_domain_trip_finished",
]
