from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, StringConstraints, TypeAdapter
from sqlalchemy import delete, exists, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.trip_plans.domain import (
    Coordinate,
    DirectionVisit,
    LineStringGeometry,
    RoadNodePoint,
    RoadSegment,
    ScheduleItem,
    StopPoint,
    UrbanHighwayType,
)
from app.modules.trip_plans.graph import merge_edge_geometries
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


type OsmId = Annotated[int, Field(ge=1, le=2**63 - 1)]
type OsmName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]+$")
]
type OsmEdge = tuple[
    OsmId, UrbanHighwayType, Annotated[tuple[OsmId, ...], Field(min_length=2)]
]


@dataclass(frozen=True)
class OsmDirection:
    stops: Annotated[tuple[OsmId, ...], Field(min_length=2)]
    plan: Annotated[tuple[OsmEdge, ...], Field(min_length=1)]
    detour: tuple[OsmEdge, ...] = ()
    number: OsmId | None = None
    minutes: tuple[Annotated[int, Field(ge=0)], ...] = ()


@dataclass(frozen=True)
class OsmCatalog:
    nodes: dict[
        OsmId,
        tuple[
            Annotated[float, Field(ge=-180, le=180)],
            Annotated[float, Field(ge=-90, le=90)],
        ],
    ]
    stops: dict[OsmId, OsmName]
    directions: Annotated[dict[OsmName, OsmDirection], Field(min_length=1)]


_osm_catalog = TypeAdapter(OsmCatalog)


def _dt(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=_TZ)


def build_urban_catalog() -> CatalogSeed:
    # The original demo identifies the v1 directions that can be upgraded safely.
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


def _osm_edges(
    direction_id: str, source: OsmDirection, nodes: dict[int, Coordinate]
) -> tuple[RoadSegment, ...]:
    return tuple(
        RoadSegment(
            edge_id=f"{direction_id}-osm-{kind}-{index}",
            direction_id=direction_id,
            way_id=way_id,
            from_node_id=node_ids[0],
            to_node_id=node_ids[-1],
            highway=highway,
            geometry=LineStringGeometry(tuple(nodes[node_id] for node_id in node_ids)),
            on_plan=kind == "plan",
        )
        for kind, edges in (("plan", source.plan), ("detour", source.detour))
        for index, (way_id, highway, node_ids) in enumerate(edges, start=1)
    )


def build_tyumen_catalog() -> CatalogSeed:
    return _build_osm_catalog("tyumen_routes.json", "osm-tyumen-v3")


def _build_osm_catalog(filename: str, version: str) -> CatalogSeed:
    source = _osm_catalog.validate_json(Path(__file__).with_name(filename).read_bytes())
    return build_catalog(source, version)


def build_catalog(source: OsmCatalog, version: str) -> CatalogSeed:
    legacy = build_urban_catalog()
    routes: dict[str, RouteSeed] = {}
    trips: list[TripSeed] = []
    original = {plan.direction_id: plan for plan in legacy.directions}
    directions: list[DirectionSeed] = []
    road_edges: list[RoadSegment] = []
    for direction_id, route in source.directions.items():
        for path in (route.plan, route.detour):
            if any(a[2][-1] != b[2][0] for a, b in pairwise(path)):
                msg = f"Disconnected OSM path in {direction_id}"
                raise ValueError(msg)
        edges = _osm_edges(direction_id, route, source.nodes)
        road_edges.extend(edges)
        visit_ids = tuple(f"{direction_id}-v{i}" for i in range(len(route.stops)))
        if route.number is None:
            route_id = original[direction_id].route_id
            routes[route_id] = next(r for r in legacy.routes if r.route_id == route_id)
            departures = [t for t in legacy.trips if t.direction_id == direction_id]
            if not route.minutes and len(route.stops) != len(
                original[direction_id].visits
            ):
                msg = "Missing minutes for changed stop sequence"
                raise ValueError(msg)
            if not route.minutes:
                visit_ids = tuple(v.visit_id for v in original[direction_id].visits)
        else:
            route_id = f"r{route.number}"
            routes[route_id] = RouteSeed(route_id, f"№ {route.number}")
            departures = [
                TripSeed(
                    f"{direction_id}-0800", direction_id, _dt(2026, 11, 28, 8, 0), ()
                )
            ]
        for trip in departures:
            if route.minutes:
                schedule = tuple(
                    ScheduleItem(
                        visit_id,
                        "departure" if i == 0 else "arrival",
                        trip.departure_at + timedelta(minutes=minutes),
                        "estimated",
                    )
                    for i, (visit_id, minutes) in enumerate(
                        zip(visit_ids, route.minutes, strict=True)
                    )
                )
                trips.append(replace(trip, schedule=schedule))
            else:
                trips.append(trip)
        directions.append(
            DirectionSeed(
                direction_id=direction_id,
                route_id=route_id,
                timezone=URBAN_TIMEZONE,
                plan_version=version,
                from_stop_name=source.stops[route.stops[0]],
                to_stop_name=source.stops[route.stops[-1]],
                geometry=merge_edge_geometries(tuple(e for e in edges if e.on_plan)),
                visits=tuple(
                    DirectionVisit(visit_id, f"osm-{node_id}")
                    for visit_id, node_id in zip(visit_ids, route.stops, strict=True)
                ),
            )
        )
    endpoints = sorted(
        {node for edge in road_edges for node in (edge.from_node_id, edge.to_node_id)}
    )
    return replace(
        legacy,
        routes=tuple(routes.values()),
        trips=tuple(trips),
        directions=tuple(directions),
        stops=tuple(
            StopPoint(f"osm-{node_id}", name, source.nodes[node_id])
            for node_id, name in source.stops.items()
        ),
        road_nodes=tuple(RoadNodePoint(node, source.nodes[node]) for node in endpoints),
        road_edges=tuple(road_edges),
    )


def _road_edge_row(edge: RoadSegment) -> RoadEdge:
    return RoadEdge(
        edge_id=edge.edge_id,
        direction_id=edge.direction_id,
        way_id=edge.way_id,
        from_node_id=edge.from_node_id,
        to_node_id=edge.to_node_id,
        highway=edge.highway,
        geometry=_dump_linestring(edge.geometry),
        on_plan=edge.on_plan,
    )


def _stop_row(stop: StopPoint) -> Stop:
    return Stop(
        stop_id=stop.stop_id,
        name=stop.name,
        longitude=stop.coordinates[0],
        latitude=stop.coordinates[1],
    )


def _road_node_row(node: RoadNodePoint) -> RoadNode:
    return RoadNode(
        node_id=node.node_id,
        longitude=node.coordinates[0],
        latitude=node.coordinates[1],
    )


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
    catalog = build_tyumen_catalog()
    if occupied:
        return await _update_demo_directions(session, catalog)
    return await insert_catalog(session, catalog)


def _schedule_entry(trip_id: str, item: ScheduleItem) -> ScheduleEntry:
    return ScheduleEntry(
        trip_id=trip_id,
        visit_id=item.visit_id,
        event=item.event,
        planned_at=item.planned_at,
        source=item.source,
    )


async def insert_catalog(session: AsyncSession, catalog: CatalogSeed) -> bool:
    routes = [Route(route_id=r.route_id, name=r.name) for r in catalog.routes]
    session.add_all(routes)
    await _insert_osm_references(session, catalog.stops, catalog.road_nodes)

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

    session.add_all(_road_edge_row(edge) for edge in catalog.road_edges)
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
        entries.extend(_schedule_entry(t.trip_id, item) for item in t.schedule)

    session.add_all(trips)
    await session.flush()
    session.add_all(entries)
    await session.flush()
    return True


def _matches_legacy(
    row: Direction,
    plan: DirectionSeed,
    edges: tuple[RoadSegment, ...],
    stops: dict[str, StopPoint],
) -> bool:
    if (
        row.plan_version != plan.plan_version
        or row.route_id != plan.route_id
        or row.geometry != _dump_linestring(plan.geometry)
        or row.from_stop_name != plan.from_stop_name
        or row.to_stop_name != plan.to_stop_name
        or row.timezone != plan.timezone
    ):
        return False
    visits = sorted(row.visits, key=lambda visit: visit.position)
    if tuple(
        (visit.position, visit.visit_id, visit.stop_id) for visit in visits
    ) != tuple(
        (position, visit.visit_id, visit.stop_id)
        for position, visit in enumerate(plan.visits, start=1)
    ):
        return False
    if any(_stored_stop(visit.stop) != stops[visit.stop_id] for visit in visits):
        return False
    return len(row.road_edges) == len(edges) and all(
        (
            stored.edge_id,
            stored.way_id,
            stored.from_node_id,
            stored.to_node_id,
            stored.highway,
            stored.geometry,
            stored.on_plan,
        )
        == (
            expected.edge_id,
            expected.way_id,
            expected.from_node_id,
            expected.to_node_id,
            expected.highway,
            _dump_linestring(expected.geometry),
            expected.on_plan,
        )
        for stored, expected in zip(row.road_edges, edges, strict=True)
    )


def _stored_stop(stop: Stop) -> StopPoint:
    return StopPoint(
        stop.stop_id, stop.name, (float(stop.longitude), float(stop.latitude))
    )


async def _insert_osm_references(
    session: AsyncSession,
    stops: tuple[StopPoint, ...],
    nodes: tuple[RoadNodePoint, ...],
) -> None:
    existing_stops = {
        row.stop_id: row
        for row in await session.scalars(
            select(Stop).where(Stop.stop_id.in_(stop.stop_id for stop in stops))
        )
    }
    for stop in stops:
        found = existing_stops.get(stop.stop_id)
        if found is None:
            session.add(_stop_row(stop))
        elif (float(found.longitude), float(found.latitude)) != stop.coordinates:
            msg = f"Conflicting coordinates for OSM stop {stop.stop_id}"
            raise ValueError(msg)
    existing_nodes = {
        row.node_id: row
        for row in await session.scalars(
            select(RoadNode).where(RoadNode.node_id.in_(node.node_id for node in nodes))
        )
    }
    for node in nodes:
        found_node = existing_nodes.get(node.node_id)
        if found_node is None:
            session.add(_road_node_row(node))
        elif (
            float(found_node.longitude),
            float(found_node.latitude),
        ) != node.coordinates:
            msg = f"Conflicting coordinates for OSM road node {node.node_id}"
            raise ValueError(msg)
    await session.flush()


def _matches_timetable(row: Direction, trips: tuple[TripSeed, ...]) -> bool:
    expected = {t.trip_id: t for t in trips if t.direction_id == row.direction_id}
    if len(row.trips) != len(expected):
        return False
    for trip in row.trips:
        original = expected.get(trip.trip_id)
        if original is None or trip.departure_at != original.departure_at:
            return False
        entries = {
            (e.visit_id, e.event, e.planned_at, e.source) for e in trip.schedule_entries
        }
        if entries != {
            (e.visit_id, e.event, e.planned_at, e.source) for e in original.schedule
        }:
            return False
    return True


def _matching_directions(
    existing: dict[str, Direction], seed: CatalogSeed
) -> dict[str, Direction]:
    stops = {stop.stop_id: stop for stop in seed.stops}
    matches = {}
    for plan in seed.directions:
        row = existing.get(plan.direction_id)
        if row is None or row.plan_version != plan.plan_version:
            continue
        edges = tuple(e for e in seed.road_edges if e.direction_id == plan.direction_id)
        if _matches_legacy(row, plan, edges, stops) and _matches_timetable(
            row, seed.trips
        ):
            matches[row.direction_id] = row
    return matches


async def _update_demo_directions(session: AsyncSession, catalog: CatalogSeed) -> bool:
    legacy = build_urban_catalog()
    previous = _build_osm_catalog("tyumen_routes_v1.json", "osm-tyumen-v1")
    corridors = _build_osm_catalog("tyumen_routes_v2.json", "osm-tyumen-v2")
    new_plans = {plan.direction_id: plan for plan in catalog.directions}
    rows = await session.scalars(
        select(Direction)
        .where(Direction.direction_id.in_(new_plans))
        .options(
            selectinload(Direction.visits).selectinload(Visit.stop),
            selectinload(Direction.road_edges),
            selectinload(Direction.trips).selectinload(Trip.schedule_entries),
        )
        .with_for_update()
    )
    existing = {row.direction_id: row for row in rows}
    eligible = (
        _matching_directions(existing, legacy)
        | _matching_directions(existing, previous)
        | _matching_directions(existing, corridors)
    )
    if not eligible and not _matching_directions(existing, catalog):
        return False
    existing_routes = set(await session.scalars(select(Route.route_id)))
    additions = tuple(
        r
        for r in catalog.routes
        if r.route_id not in existing_routes and r not in legacy.routes
    )
    if additions:
        route_ids = {r.route_id for r in additions}
        plans = tuple(d for d in catalog.directions if d.route_id in route_ids)
        ids = {d.direction_id for d in plans}
        new_edges = tuple(e for e in catalog.road_edges if e.direction_id in ids)
        stop_ids = {v.stop_id for d in plans for v in d.visits}
        nodes = {n for e in new_edges for n in (e.from_node_id, e.to_node_id)}
        await insert_catalog(
            session,
            CatalogSeed(
                additions,
                tuple(s for s in catalog.stops if s.stop_id in stop_ids),
                plans,
                tuple(t for t in catalog.trips if t.direction_id in ids),
                tuple(n for n in catalog.road_nodes if n.node_id in nodes),
                new_edges,
            ),
        )
    if not eligible:
        return bool(additions)

    edges = tuple(e for e in catalog.road_edges if e.direction_id in eligible)
    node_ids = {node for e in edges for node in (e.from_node_id, e.to_node_id)}
    stop_ids = {
        visit.stop_id for direction in eligible for visit in new_plans[direction].visits
    }
    await _insert_osm_references(
        session,
        tuple(stop for stop in catalog.stops if stop.stop_id in stop_ids),
        tuple(node for node in catalog.road_nodes if node.node_id in node_ids),
    )
    for direction_id, direction in eligible.items():
        plan = new_plans[direction_id]
        direction.plan_version = plan.plan_version
        direction.from_stop_name = plan.from_stop_name
        direction.to_stop_name = plan.to_stop_name
        direction.geometry = _dump_linestring(plan.geometry)
    # Schedule entries reference visits with ON DELETE CASCADE. Keep the trip
    # rows and their public IDs while replacing the matched demo timetable.
    await session.execute(delete(Visit).where(Visit.direction_id.in_(eligible)))
    for plan in new_plans.values():
        if plan.direction_id in eligible:
            session.add_all(
                Visit(
                    direction_id=plan.direction_id,
                    visit_id=v.visit_id,
                    stop_id=v.stop_id,
                    position=i,
                )
                for i, v in enumerate(plan.visits, 1)
            )
    await session.flush()
    session.add_all(
        _schedule_entry(trip.trip_id, item)
        for trip in catalog.trips
        if trip.direction_id in eligible
        for item in trip.schedule
    )
    await session.execute(delete(RoadEdge).where(RoadEdge.direction_id.in_(eligible)))
    session.add_all(_road_edge_row(edge) for edge in edges)
    return True
