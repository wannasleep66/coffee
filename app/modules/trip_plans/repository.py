from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.trip_plans.domain import (
    CatalogSeed,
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
    RoadNode,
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


def _dump_linestring(geometry: LineStringGeometry) -> dict[str, Any]:
    return {
        "type": geometry.type,
        "coordinates": [[lon, lat] for lon, lat in geometry.coordinates],
    }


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

    async def is_catalog_empty(self) -> bool:
        count = await self.session.scalar(select(func.count(Route.id)))
        return (count or 0) == 0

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

    async def replace_catalog(self, catalog: CatalogSeed) -> None:
        await self.session.execute(delete(ScheduleEntry))
        await self.session.execute(delete(Trip))
        await self.session.execute(delete(Visit))
        await self.session.execute(delete(RoadEdge))
        await self.session.execute(delete(RoadNode))
        await self.session.execute(delete(Direction))
        await self.session.execute(delete(Stop))
        await self.session.execute(delete(Route))

        routes: Sequence[Route] = [
            Route(route_id=r.route_id, name=r.name) for r in catalog.routes
        ]
        stops: Sequence[Stop] = [
            Stop(
                stop_id=s.stop_id,
                name=s.name,
                longitude=s.coordinates[0],
                latitude=s.coordinates[1],
            )
            for s in catalog.stops
        ]
        road_nodes: Sequence[RoadNode] = [
            RoadNode(
                node_id=n.node_id,
                longitude=n.coordinates[0],
                latitude=n.coordinates[1],
            )
            for n in catalog.road_nodes
        ]
        self.session.add_all(routes)
        self.session.add_all(stops)
        self.session.add_all(road_nodes)
        await self.session.flush()

        directions: list[Direction] = []
        visits: list[Visit] = []
        for d in catalog.directions:
            directions.append(
                Direction(
                    direction_id=d.direction_id,
                    route_id=d.route_id,
                    plan_version=d.plan_version,
                    from_stop_name=d.from_stop_name,
                    to_stop_name=d.to_stop_name,
                    timezone=d.timezone,
                    geometry=_dump_linestring(d.geometry),
                )
            )
            for position, v in enumerate(d.visits, start=1):
                visits.append(
                    Visit(
                        direction_id=d.direction_id,
                        visit_id=v.visit_id,
                        stop_id=v.stop_id,
                        position=position,
                    )
                )

        self.session.add_all(directions)
        await self.session.flush()
        self.session.add_all(visits)

        road_edges: Sequence[RoadEdge] = [
            RoadEdge(
                edge_id=e.edge_id,
                direction_id=e.direction_id,
                way_id=e.way_id,
                from_node_id=e.from_node_id,
                to_node_id=e.to_node_id,
                highway=e.highway,
                geometry=_dump_linestring(e.geometry),
                on_plan=e.on_plan,
            )
            for e in catalog.road_edges
        ]
        self.session.add_all(road_edges)
        await self.session.flush()

        trips: list[Trip] = []
        entries: list[ScheduleEntry] = []
        for t in catalog.trips:
            trips.append(
                Trip(
                    trip_id=t.trip_id,
                    direction_id=t.direction_id,
                    departure_at=t.departure_at,
                )
            )
            entries.extend(
                ScheduleEntry(
                    trip_id=t.trip_id,
                    visit_id=item.visit_id,
                    event=item.event,
                    planned_at=item.planned_at,
                    source=item.source,
                )
                for item in t.schedule
            )

        self.session.add_all(trips)
        await self.session.flush()
        self.session.add_all(entries)
        await self.session.flush()
