from typing import Literal

from pydantic import AwareDatetime, BaseModel

from app.modules.trip_plans.domain import (
    ScheduleEventType,
    ScheduleTimeSource,
)


class DirectionSummarySchema(BaseModel):
    direction_id: str
    from_stop_name: str
    to_stop_name: str


class RouteSummarySchema(BaseModel):
    route_id: str
    name: str
    directions: list[DirectionSummarySchema]


class LineStringGeometrySchema(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]]


class StopSchema(BaseModel):
    stop_id: str
    name: str
    coordinates: tuple[float, float]


class VisitSchema(BaseModel):
    visit_id: str
    stop_id: str


class TripSummarySchema(BaseModel):
    trip_id: str
    departure_at: AwareDatetime


class DirectionPlanSchema(BaseModel):
    route_id: str
    direction_id: str
    plan_version: str
    timezone: str
    geometry: LineStringGeometrySchema
    stops: list[StopSchema]
    visits: list[VisitSchema]
    trips: list[TripSummarySchema]


class ScheduleEntrySchema(BaseModel):
    visit_id: str
    event: ScheduleEventType
    planned_at: AwareDatetime
    source: ScheduleTimeSource


class TripPlanSchema(BaseModel):
    trip_id: str
    direction_id: str
    plan_version: str
    schedule: list[ScheduleEntrySchema]
