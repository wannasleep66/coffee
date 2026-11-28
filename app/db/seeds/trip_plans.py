from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import exists, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.trip_plans.domain import (
    DirectionVisit,
    LineStringGeometry,
    RoadNodePoint,
    RoadSegment,
    ScheduleItem,
    StopPoint,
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

URBAN_TIMEZONE = "Asia/Yekaterinburg"
_TZ = ZoneInfo(URBAN_TIMEZONE)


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


def _dt(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=_TZ)


def build_urban_catalog() -> CatalogSeed:
    routes = (
        RouteSeed(route_id="r7", name="№ 7"),
        RouteSeed(route_id="r30", name="№ 30"),
    )

    stops = (
        StopPoint(
            stop_id="station",
            name="Вокзал",
            coordinates=(65.534328, 57.145612),
        ),
        StopPoint(
            stop_id="dk-stroitel",
            name="ДК «Строитель»",
            coordinates=(65.541840, 57.152410),
        ),
        StopPoint(
            stop_id="square",
            name="Центральная площадь",
            coordinates=(65.534410, 57.155320),
        ),
        StopPoint(
            stop_id="university",
            name="Университет",
            coordinates=(65.528910, 57.156980),
        ),
        StopPoint(
            stop_id="color-blvd",
            name="Цветной бульвар",
            coordinates=(65.538210, 57.150890),
        ),
        StopPoint(
            stop_id="philharmonic",
            name="Филармония",
            coordinates=(65.540950, 57.154180),
        ),
        StopPoint(
            stop_id="med-academy",
            name="Медакадемия",
            coordinates=(65.562140, 57.139820),
        ),
    )

    road_nodes = (
        RoadNodePoint(node_id=101001, coordinates=(65.534328, 57.145612)),
        RoadNodePoint(node_id=101002, coordinates=(65.541840, 57.152410)),
        RoadNodePoint(node_id=101003, coordinates=(65.534410, 57.155320)),
        RoadNodePoint(node_id=101004, coordinates=(65.528910, 57.156980)),
        RoadNodePoint(node_id=101005, coordinates=(65.538210, 57.150890)),
        RoadNodePoint(node_id=101006, coordinates=(65.540950, 57.154180)),
        RoadNodePoint(node_id=101007, coordinates=(65.562140, 57.139820)),
        RoadNodePoint(node_id=101008, coordinates=(65.531200, 57.151100)),
        RoadNodePoint(node_id=101009, coordinates=(65.548900, 57.146200)),
    )

    directions = (
        DirectionSeed(
            direction_id="d7-loop",
            route_id="r7",
            plan_version="v1",
            from_stop_name="Вокзал",
            to_stop_name="Вокзал",
            timezone=URBAN_TIMEZONE,
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534328, 57.145612),
                    (65.538210, 57.150890),
                    (65.541840, 57.152410),
                    (65.534410, 57.155320),
                    (65.528910, 57.156980),
                    (65.531200, 57.151100),
                    (65.534328, 57.145612),
                )
            ),
            visits=(
                DirectionVisit(visit_id="v7-start", stop_id="station"),
                DirectionVisit(visit_id="v7-stroitel", stop_id="dk-stroitel"),
                DirectionVisit(visit_id="v7-square", stop_id="square"),
                DirectionVisit(visit_id="v7-university", stop_id="university"),
                DirectionVisit(visit_id="v7-finish", stop_id="station"),
            ),
        ),
        DirectionSeed(
            direction_id="d30-outbound",
            route_id="r30",
            plan_version="v1",
            from_stop_name="Вокзал",
            to_stop_name="Медакадемия",
            timezone=URBAN_TIMEZONE,
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534328, 57.145612),
                    (65.538210, 57.150890),
                    (65.534410, 57.155320),
                    (65.548900, 57.146200),
                    (65.562140, 57.139820),
                )
            ),
            visits=(
                DirectionVisit(visit_id="v30-out-1", stop_id="station"),
                DirectionVisit(visit_id="v30-out-2", stop_id="color-blvd"),
                DirectionVisit(visit_id="v30-out-3", stop_id="square"),
                DirectionVisit(visit_id="v30-out-4", stop_id="med-academy"),
            ),
        ),
        DirectionSeed(
            direction_id="d30-inbound",
            route_id="r30",
            plan_version="v1",
            from_stop_name="Медакадемия",
            to_stop_name="Вокзал",
            timezone=URBAN_TIMEZONE,
            geometry=LineStringGeometry(
                coordinates=(
                    (65.562140, 57.139820),
                    (65.548900, 57.146200),
                    (65.540950, 57.154180),
                    (65.538210, 57.150890),
                    (65.534328, 57.145612),
                )
            ),
            visits=(
                DirectionVisit(visit_id="v30-in-1", stop_id="med-academy"),
                DirectionVisit(visit_id="v30-in-2", stop_id="philharmonic"),
                DirectionVisit(visit_id="v30-in-3", stop_id="color-blvd"),
                DirectionVisit(visit_id="v30-in-4", stop_id="station"),
            ),
        ),
    )

    road_edges = (
        RoadSegment(
            edge_id="e7-plan-1",
            direction_id="d7-loop",
            way_id=50101,
            from_node_id=101001,
            to_node_id=101002,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534328, 57.145612),
                    (65.538210, 57.150890),
                    (65.541840, 57.152410),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e7-plan-2",
            direction_id="d7-loop",
            way_id=50102,
            from_node_id=101002,
            to_node_id=101003,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.541840, 57.152410),
                    (65.534410, 57.155320),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e7-plan-3",
            direction_id="d7-loop",
            way_id=50103,
            from_node_id=101003,
            to_node_id=101004,
            highway="secondary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534410, 57.155320),
                    (65.528910, 57.156980),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e7-plan-4",
            direction_id="d7-loop",
            way_id=50104,
            from_node_id=101004,
            to_node_id=101001,
            highway="secondary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.528910, 57.156980),
                    (65.531200, 57.151100),
                    (65.534328, 57.145612),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e7-detour-1",
            direction_id="d7-loop",
            way_id=50198,
            from_node_id=101002,
            to_node_id=101006,
            highway="tertiary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.541840, 57.152410),
                    (65.540950, 57.154180),
                )
            ),
            on_plan=False,
        ),
        RoadSegment(
            edge_id="e7-detour-2",
            direction_id="d7-loop",
            way_id=50199,
            from_node_id=101006,
            to_node_id=101004,
            highway="tertiary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.540950, 57.154180),
                    (65.528910, 57.156980),
                )
            ),
            on_plan=False,
        ),
        RoadSegment(
            edge_id="e30-out-plan-1",
            direction_id="d30-outbound",
            way_id=50201,
            from_node_id=101001,
            to_node_id=101005,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534328, 57.145612),
                    (65.538210, 57.150890),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-out-plan-2",
            direction_id="d30-outbound",
            way_id=50202,
            from_node_id=101005,
            to_node_id=101003,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.538210, 57.150890),
                    (65.534410, 57.155320),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-out-plan-3",
            direction_id="d30-outbound",
            way_id=50203,
            from_node_id=101003,
            to_node_id=101007,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534410, 57.155320),
                    (65.548900, 57.146200),
                    (65.562140, 57.139820),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-out-detour-1",
            direction_id="d30-outbound",
            way_id=50298,
            from_node_id=101005,
            to_node_id=101006,
            highway="residential",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.538210, 57.150890),
                    (65.540950, 57.154180),
                )
            ),
            on_plan=False,
        ),
        RoadSegment(
            edge_id="e30-out-detour-2",
            direction_id="d30-outbound",
            way_id=50299,
            from_node_id=101006,
            to_node_id=101007,
            highway="secondary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.540950, 57.154180),
                    (65.548900, 57.146200),
                    (65.562140, 57.139820),
                )
            ),
            on_plan=False,
        ),
        RoadSegment(
            edge_id="e30-in-plan-1",
            direction_id="d30-inbound",
            way_id=50301,
            from_node_id=101007,
            to_node_id=101006,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.562140, 57.139820),
                    (65.548900, 57.146200),
                    (65.540950, 57.154180),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-in-plan-2",
            direction_id="d30-inbound",
            way_id=50302,
            from_node_id=101006,
            to_node_id=101005,
            highway="secondary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.540950, 57.154180),
                    (65.538210, 57.150890),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-in-plan-3",
            direction_id="d30-inbound",
            way_id=50303,
            from_node_id=101005,
            to_node_id=101001,
            highway="primary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.538210, 57.150890),
                    (65.534328, 57.145612),
                )
            ),
            on_plan=True,
        ),
        RoadSegment(
            edge_id="e30-in-detour-1",
            direction_id="d30-inbound",
            way_id=50398,
            from_node_id=101007,
            to_node_id=101003,
            highway="secondary",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.562140, 57.139820),
                    (65.548900, 57.146200),
                    (65.534410, 57.155320),
                )
            ),
            on_plan=False,
        ),
        RoadSegment(
            edge_id="e30-in-detour-2",
            direction_id="d30-inbound",
            way_id=50399,
            from_node_id=101003,
            to_node_id=101005,
            highway="residential",
            geometry=LineStringGeometry(
                coordinates=(
                    (65.534410, 57.155320),
                    (65.538210, 57.150890),
                )
            ),
            on_plan=False,
        ),
    )

    trips = (
        TripSeed(
            trip_id="t101",
            direction_id="d7-loop",
            departure_at=_dt(2026, 11, 28, 23, 50),
            schedule=(
                ScheduleItem(
                    visit_id="v7-start",
                    event="departure",
                    planned_at=_dt(2026, 11, 28, 23, 50),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v7-stroitel",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 23, 56),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v7-square",
                    event="arrival",
                    planned_at=_dt(2026, 11, 29, 0, 2),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v7-university",
                    event="arrival",
                    planned_at=_dt(2026, 11, 29, 0, 8),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v7-finish",
                    event="arrival",
                    planned_at=_dt(2026, 11, 29, 0, 15),
                    source="published",
                ),
            ),
        ),
        TripSeed(
            trip_id="t301",
            direction_id="d30-outbound",
            departure_at=_dt(2026, 11, 28, 8, 10),
            schedule=(
                ScheduleItem(
                    visit_id="v30-out-1",
                    event="departure",
                    planned_at=_dt(2026, 11, 28, 8, 10),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-out-2",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 16),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v30-out-3",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 22),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-out-4",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 34),
                    source="published",
                ),
            ),
        ),
        TripSeed(
            trip_id="t302",
            direction_id="d30-inbound",
            departure_at=_dt(2026, 11, 28, 8, 0),
            schedule=(
                ScheduleItem(
                    visit_id="v30-in-1",
                    event="departure",
                    planned_at=_dt(2026, 11, 28, 8, 0),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-2",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 9),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-3",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 15),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v30-in-4",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 24),
                    source="published",
                ),
            ),
        ),
        TripSeed(
            trip_id="t303",
            direction_id="d30-inbound",
            departure_at=_dt(2026, 11, 28, 8, 0),
            schedule=(
                ScheduleItem(
                    visit_id="v30-in-1",
                    event="departure",
                    planned_at=_dt(2026, 11, 28, 8, 0),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-2",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 10),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-3",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 16),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v30-in-4",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 25),
                    source="published",
                ),
            ),
        ),
        TripSeed(
            trip_id="t304",
            direction_id="d30-inbound",
            departure_at=_dt(2026, 11, 28, 8, 20),
            schedule=(
                ScheduleItem(
                    visit_id="v30-in-1",
                    event="departure",
                    planned_at=_dt(2026, 11, 28, 8, 20),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-2",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 29),
                    source="published",
                ),
                ScheduleItem(
                    visit_id="v30-in-3",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 35),
                    source="estimated",
                ),
                ScheduleItem(
                    visit_id="v30-in-4",
                    event="arrival",
                    planned_at=_dt(2026, 11, 28, 8, 44),
                    source="published",
                ),
            ),
        ),
    )

    return CatalogSeed(
        routes=routes,
        stops=stops,
        directions=directions,
        trips=trips,
        road_nodes=road_nodes,
        road_edges=road_edges,
    )


def _dump_linestring(geometry: LineStringGeometry) -> dict[str, object]:
    return {
        "type": geometry.type,
        "coordinates": [[lon, lat] for lon, lat in geometry.coordinates],
    }


async def seed_trip_plans(session: AsyncSession) -> bool:
    # Every other catalog table references one of these three roots.
    await session.execute(
        text("LOCK TABLE routes, stops, road_nodes IN SHARE ROW EXCLUSIVE MODE")
    )
    occupied = await session.scalar(
        select(
            or_(
                exists().select_from(Route),
                exists().select_from(Stop),
                exists().select_from(RoadNode),
            )
        )
    )
    if occupied:
        return False
    catalog = build_urban_catalog()
    routes = [Route(route_id=r.route_id, name=r.name) for r in catalog.routes]
    stops = [
        Stop(
            stop_id=s.stop_id,
            name=s.name,
            longitude=s.coordinates[0],
            latitude=s.coordinates[1],
        )
        for s in catalog.stops
    ]
    road_nodes = [
        RoadNode(
            node_id=n.node_id,
            longitude=n.coordinates[0],
            latitude=n.coordinates[1],
        )
        for n in catalog.road_nodes
    ]
    session.add_all(routes)
    session.add_all(stops)
    session.add_all(road_nodes)
    await session.flush()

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

    session.add_all(directions)
    await session.flush()
    session.add_all(visits)

    road_edges = [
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
    session.add_all(road_edges)
    await session.flush()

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

    session.add_all(trips)
    await session.flush()
    session.add_all(entries)
    await session.flush()
    return True
