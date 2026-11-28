from datetime import datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.trip_plans.domain import (
    Coordinate,
    DirectionPlan,
    DirectionRoadNetwork,
    DirectionSummary,
    DirectionVisit,
    LineStringGeometry,
    PlannedStopVisit,
    ResolvedTripPlan,
    RoadNodePoint,
    RoadSegment,
    RouteSummary,
    ScheduleEventType,
    ScheduleItem,
    ScheduleTimeSource,
    StopPoint,
    TripSchedulePlan,
    TripSummary,
    UrbanHighwayType,
)
from app.modules.trip_plans.models import (
    Direction,
    RoadEdge,
    Route,
    ScheduleEntry,
    Stop,
    Trip,
    Visit,
)


def _parse_linestring(payload: dict[str, Any]) -> LineStringGeometry:
    raw_coords = payload.get("coordinates", [])
    coords = tuple((float(pt[0]), float(pt[1])) for pt in raw_coords)
    return LineStringGeometry(coordinates=coords)


def _to_stop_point(stop: Stop) -> StopPoint:
    coords: Coordinate = (float(stop.longitude), float(stop.latitude))
    return StopPoint(stop_id=stop.stop_id, name=stop.name, coordinates=coords)


def _localize_datetime(value: datetime, timezone_name: str) -> datetime:
    return value.astimezone(ZoneInfo(timezone_name))


class TripPlanRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_routes(self) -> list[RouteSummary]:
        stmt = select(Route).options(selectinload(Route.directions)).order_by(Route.id)
        rows = (await self.session.scalars(stmt)).all()
        return [
            RouteSummary(
                route_id=row.route_id,
                name=row.name,
                directions=tuple(
                    DirectionSummary(
                        direction_id=direction.direction_id,
                        from_stop_name=direction.from_stop_name,
                        to_stop_name=direction.to_stop_name,
                    )
                    for direction in row.directions
                ),
            )
            for row in rows
        ]

    async def find_direction(self, direction_id: str) -> DirectionPlan | None:
        stmt = (
            select(Direction)
            .where(Direction.direction_id == direction_id)
            .options(
                selectinload(Direction.visits).selectinload(Visit.stop),
                selectinload(Direction.trips),
            )
        )
        row = await self.session.scalar(stmt)
        if row is None:
            return None

        ordered_visits = sorted(row.visits, key=lambda v: v.position)
        unique_stops: list[StopPoint] = []
        seen_stop_ids: set[str] = set()
        for visit in ordered_visits:
            if visit.stop_id not in seen_stop_ids:
                seen_stop_ids.add(visit.stop_id)
                unique_stops.append(_to_stop_point(visit.stop))

        ordered_trips = sorted(
            row.trips,
            key=lambda t: (t.departure_at, t.trip_id),
        )

        return DirectionPlan(
            route_id=row.route_id,
            direction_id=row.direction_id,
            plan_version=row.plan_version,
            timezone=row.timezone,
            geometry=_parse_linestring(row.geometry),
            stops=tuple(unique_stops),
            visits=tuple(
                DirectionVisit(visit_id=v.visit_id, stop_id=v.stop_id)
                for v in ordered_visits
            ),
            trips=tuple(
                TripSummary(
                    trip_id=t.trip_id,
                    departure_at=_localize_datetime(t.departure_at, row.timezone),
                )
                for t in ordered_trips
            ),
        )

    async def find_trip_plan(self, trip_id: str) -> TripSchedulePlan | None:
        stmt = (
            select(Trip)
            .where(Trip.trip_id == trip_id)
            .options(
                selectinload(Trip.direction),
                selectinload(Trip.schedule_entries).selectinload(ScheduleEntry.visit),
            )
        )
        row = await self.session.scalar(stmt)
        if row is None:
            return None

        ordered_entries = sorted(
            row.schedule_entries,
            key=lambda entry: entry.visit.position,
        )

        return TripSchedulePlan(
            trip_id=row.trip_id,
            direction_id=row.direction_id,
            plan_version=row.direction.plan_version,
            schedule=tuple(
                ScheduleItem(
                    visit_id=entry.visit_id,
                    event=cast("ScheduleEventType", entry.event),
                    planned_at=_localize_datetime(
                        entry.planned_at, row.direction.timezone
                    ),
                    source=cast("ScheduleTimeSource", entry.source),
                )
                for entry in ordered_entries
            ),
        )

    async def find_resolved_trip_plan(self, trip_id: str) -> ResolvedTripPlan | None:
        stmt = (
            select(Trip)
            .where(Trip.trip_id == trip_id)
            .options(
                selectinload(Trip.direction)
                .selectinload(Direction.visits)
                .selectinload(Visit.stop),
                selectinload(Trip.schedule_entries)
                .selectinload(ScheduleEntry.visit)
                .selectinload(Visit.stop),
            )
        )
        row = await self.session.scalar(stmt)
        if row is None:
            return None

        direction = row.direction
        ordered_visits = sorted(direction.visits, key=lambda v: v.position)
        unique_stops: list[StopPoint] = []
        seen_stop_ids: set[str] = set()
        for visit in ordered_visits:
            if visit.stop_id not in seen_stop_ids:
                seen_stop_ids.add(visit.stop_id)
                unique_stops.append(_to_stop_point(visit.stop))

        ordered_entries = sorted(
            row.schedule_entries,
            key=lambda entry: entry.visit.position,
        )
        planned_visits = tuple(
            PlannedStopVisit(
                position=entry.visit.position,
                visit_id=entry.visit_id,
                stop_id=entry.visit.stop_id,
                stop_name=entry.visit.stop.name,
                coordinates=(
                    float(entry.visit.stop.longitude),
                    float(entry.visit.stop.latitude),
                ),
                event=cast("ScheduleEventType", entry.event),
                planned_at=_localize_datetime(entry.planned_at, direction.timezone),
                source=cast("ScheduleTimeSource", entry.source),
            )
            for entry in ordered_entries
        )

        return ResolvedTripPlan(
            trip_id=row.trip_id,
            route_id=direction.route_id,
            direction_id=direction.direction_id,
            plan_version=direction.plan_version,
            timezone=direction.timezone,
            departure_at=_localize_datetime(row.departure_at, direction.timezone),
            geometry=_parse_linestring(direction.geometry),
            stops=tuple(unique_stops),
            visits=planned_visits,
        )

    async def find_direction_road_network(
        self, direction_id: str
    ) -> DirectionRoadNetwork | None:
        stmt = (
            select(Direction)
            .where(Direction.direction_id == direction_id)
            .options(
                selectinload(Direction.road_edges).selectinload(RoadEdge.from_node),
                selectinload(Direction.road_edges).selectinload(RoadEdge.to_node),
            )
        )
        row = await self.session.scalar(stmt)
        if row is None:
            return None

        nodes_by_id: dict[int, RoadNodePoint] = {}
        edges: list[RoadSegment] = []
        for edge in row.road_edges:
            for node in (edge.from_node, edge.to_node):
                if node.node_id not in nodes_by_id:
                    nodes_by_id[node.node_id] = RoadNodePoint(
                        node_id=node.node_id,
                        coordinates=(
                            float(node.longitude),
                            float(node.latitude),
                        ),
                    )
            edges.append(
                RoadSegment(
                    edge_id=edge.edge_id,
                    direction_id=edge.direction_id,
                    way_id=edge.way_id,
                    from_node_id=edge.from_node_id,
                    to_node_id=edge.to_node_id,
                    highway=cast("UrbanHighwayType", edge.highway),
                    geometry=_parse_linestring(edge.geometry),
                    on_plan=edge.on_plan,
                )
            )

        return DirectionRoadNetwork(
            direction_id=row.direction_id,
            plan_version=row.plan_version,
            nodes=tuple(nodes_by_id.values()),
            edges=tuple(edges),
        )
