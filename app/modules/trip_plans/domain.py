from dataclasses import dataclass
from datetime import datetime
from typing import Literal

type Coordinate = tuple[float, float]
type ScheduleEventType = Literal["departure", "arrival"]
type ScheduleTimeSource = Literal["published", "estimated"]
type UrbanHighwayType = Literal[
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "busway",
    "service",
]


@dataclass(frozen=True)
class LineStringGeometry:
    coordinates: tuple[Coordinate, ...]
    type: Literal["LineString"] = "LineString"


@dataclass(frozen=True)
class DirectionSummary:
    direction_id: str
    from_stop_name: str
    to_stop_name: str


@dataclass(frozen=True)
class RouteSummary:
    route_id: str
    name: str
    directions: tuple[DirectionSummary, ...]


@dataclass(frozen=True)
class StopPoint:
    stop_id: str
    name: str
    coordinates: Coordinate


@dataclass(frozen=True)
class DirectionVisit:
    visit_id: str
    stop_id: str


@dataclass(frozen=True)
class TripSummary:
    trip_id: str
    departure_at: datetime


@dataclass(frozen=True)
class DirectionPlan:
    route_id: str
    direction_id: str
    plan_version: str
    timezone: str
    geometry: LineStringGeometry
    stops: tuple[StopPoint, ...]
    visits: tuple[DirectionVisit, ...]
    trips: tuple[TripSummary, ...]


@dataclass(frozen=True)
class ScheduleItem:
    visit_id: str
    event: ScheduleEventType
    planned_at: datetime
    source: ScheduleTimeSource


@dataclass(frozen=True)
class TripSchedulePlan:
    trip_id: str
    direction_id: str
    plan_version: str
    schedule: tuple[ScheduleItem, ...]


@dataclass(frozen=True)
class RoadNodePoint:
    node_id: int
    coordinates: Coordinate


@dataclass(frozen=True)
class RoadSegment:
    edge_id: str
    direction_id: str
    way_id: int
    from_node_id: int
    to_node_id: int
    highway: UrbanHighwayType
    geometry: LineStringGeometry
    on_plan: bool


@dataclass(frozen=True)
class DirectionRoadNetwork:
    direction_id: str
    plan_version: str
    nodes: tuple[RoadNodePoint, ...]
    edges: tuple[RoadSegment, ...]


@dataclass(frozen=True)
class RouteSeed:
    route_id: str
    name: str


@dataclass(frozen=True)
class DirectionSeed:
    direction_id: str
    route_id: str
    plan_version: str
    from_stop_name: str
    to_stop_name: str
    timezone: str
    geometry: LineStringGeometry
    visits: tuple[DirectionVisit, ...]


@dataclass(frozen=True)
class TripSeed:
    trip_id: str
    direction_id: str
    departure_at: datetime
    schedule: tuple[ScheduleItem, ...]


@dataclass(frozen=True)
class CatalogSeed:
    routes: tuple[RouteSeed, ...]
    stops: tuple[StopPoint, ...]
    directions: tuple[DirectionSeed, ...]
    trips: tuple[TripSeed, ...]
    road_nodes: tuple[RoadNodePoint, ...]
    road_edges: tuple[RoadSegment, ...]
