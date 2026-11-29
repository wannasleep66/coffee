from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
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

KNOWN_URBAN_HIGHWAYS: frozenset[str] = frozenset(
    {
        "primary",
        "secondary",
        "tertiary",
        "residential",
        "busway",
        "service",
    }
)
KNOWN_SCHEDULE_EVENTS: frozenset[str] = frozenset({"departure", "arrival"})
KNOWN_SCHEDULE_SOURCES: frozenset[str] = frozenset({"published", "estimated"})


@dataclass(frozen=True)
class LineStringGeometry:
    coordinates: tuple[Coordinate, ...]
    type: Literal["LineString"] = "LineString"


@dataclass(frozen=True)
class DirectionSummary:
    direction_id: str
    from_stop_name: str
    to_stop_name: str


# Fixed simulation headways in minutes for the Tyumen demo catalog.
_ROUTE_HEADWAYS = {
    "r1": 30,
    "r7": 12,
    "r8": 20,
    "r30": 22,
    "r36": 45,
    "r55": 16,
    "r62": 7,
    "r85": 25,
}


def headway_minutes(route_id: str) -> int:
    return _ROUTE_HEADWAYS.get(route_id, 10)


@dataclass(frozen=True)
class RouteSummary:
    route_id: str
    name: str
    directions: tuple[DirectionSummary, ...]

    @property
    def headway_minutes(self) -> int:
        return headway_minutes(self.route_id)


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
class PlannedStopVisit:
    position: int
    visit_id: str
    stop_id: str
    stop_name: str
    coordinates: Coordinate
    event: ScheduleEventType
    planned_at: datetime
    source: ScheduleTimeSource


@dataclass(frozen=True)
class ResolvedTripPlan:
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str
    timezone: str
    departure_at: datetime
    geometry: LineStringGeometry
    stops: tuple[StopPoint, ...]
    visits: tuple[PlannedStopVisit, ...]

    def shifted(self, offset: timedelta) -> "ResolvedTripPlan":
        return replace(
            self,
            departure_at=self.departure_at.astimezone(UTC) + offset,
            visits=tuple(
                replace(visit, planned_at=visit.planned_at.astimezone(UTC) + offset)
                for visit in self.visits
            ),
        )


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
class DetourPath:
    direction_id: str
    plan_version: str
    exit_node_id: int
    rejoin_node_id: int
    bypassed_edge_ids: tuple[str, ...]
    detour_edge_ids: tuple[str, ...]
    full_edge_ids: tuple[str, ...]
    detour_geometry: LineStringGeometry
    full_geometry: LineStringGeometry
    detour_length_m: float
    full_length_m: float
