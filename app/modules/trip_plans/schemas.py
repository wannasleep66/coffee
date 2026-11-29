from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.modules.trip_plans.domain import (
    ScheduleEventType,
    ScheduleTimeSource,
    UrbanHighwayType,
)

type CoordinatesField = tuple[
    Annotated[float, Field(ge=-180, le=180)],
    Annotated[float, Field(ge=-90, le=90)],
]


class DirectionSummarySchema(BaseModel):
    direction_id: str
    from_stop_name: str
    to_stop_name: str


class RouteSummarySchema(BaseModel):
    route_id: str
    headway_minutes: int = Field(gt=0)
    name: str
    directions: list[DirectionSummarySchema]


class LineStringGeometrySchema(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[CoordinatesField] = Field(min_length=2)


class StopSchema(BaseModel):
    stop_id: str
    name: str
    coordinates: CoordinatesField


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


class RoadNodeSchema(BaseModel):
    node_id: int
    coordinates: CoordinatesField


class RoadSegmentSchema(BaseModel):
    edge_id: str
    direction_id: str
    way_id: int
    from_node_id: int
    to_node_id: int
    highway: UrbanHighwayType
    geometry: LineStringGeometrySchema
    on_plan: bool


class DirectionRoadNetworkSchema(BaseModel):
    direction_id: str
    plan_version: str
    nodes: list[RoadNodeSchema]
    edges: list[RoadSegmentSchema]


class DetourPathSchema(BaseModel):
    direction_id: str
    plan_version: str
    exit_node_id: int
    rejoin_node_id: int
    bypassed_edge_ids: list[str]
    detour_edge_ids: list[str]
    full_edge_ids: list[str]
    detour_geometry: LineStringGeometrySchema
    full_geometry: LineStringGeometrySchema
    detour_length_m: float
    full_length_m: float


class PlannedStopVisitSchema(BaseModel):
    position: int
    visit_id: str
    stop_id: str
    stop_name: str
    coordinates: CoordinatesField
    event: ScheduleEventType
    planned_at: AwareDatetime
    source: ScheduleTimeSource


class ResolvedTripPlanSchema(BaseModel):
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str
    timezone: str
    departure_at: AwareDatetime
    geometry: LineStringGeometrySchema
    stops: list[StopSchema]
    visits: list[PlannedStopVisitSchema]
