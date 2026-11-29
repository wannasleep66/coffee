from itertools import pairwise

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainValidationError, EntityConflictError
from app.db.seeds.trip_plans import (
    OsmCatalog,
    OsmDirection,
    build_catalog,
    insert_catalog,
)


def _validate_minutes(direction: OsmDirection) -> None:
    minutes = direction.minutes
    if minutes and (
        len(minutes) != len(direction.stops)
        or minutes[0] != 0
        or any(a > b for a, b in pairwise(minutes))
    ):
        msg = "invalid_stop_minutes"
        raise DomainValidationError(msg)
    if direction.number is not None and not minutes:
        msg = "invalid_stop_minutes"
        raise DomainValidationError(msg)


def _validate_catalog(source: OsmCatalog) -> None:
    if not source.stops.keys() <= source.nodes.keys():
        msg = "unknown_stop_node"
        raise DomainValidationError(msg)

    for direction_id, direction in source.directions.items():
        if "/" in direction_id or direction_id in {".", ".."}:
            msg = "invalid_direction_id"
            raise DomainValidationError(msg)
        if not set(direction.stops) <= source.stops.keys():
            msg = "unknown_stop"
            raise DomainValidationError(msg)
        _validate_minutes(direction)
        for _, _, nodes in (*direction.plan, *direction.detour):
            if not set(nodes) <= source.nodes.keys():
                msg = "unknown_road_node"
                raise DomainValidationError(msg)
            if len({source.nodes[node] for node in nodes}) < 2:  # noqa: PLR2004
                msg = "invalid_road_geometry"
                raise DomainValidationError(msg)
        path = (node for _, _, nodes in direction.plan for node in nodes)
        if not all(stop in path for stop in direction.stops):
            msg = "stops_outside_plan"
            raise DomainValidationError(msg)


async def import_routes(
    source: OsmCatalog, factory: async_sessionmaker[AsyncSession]
) -> list[str]:
    _validate_catalog(source)
    try:
        catalog = build_catalog(source, "import-v1")
    except (KeyError, ValueError, OverflowError) as exc:
        msg = "invalid_route_plan"
        raise DomainValidationError(msg) from exc

    try:
        async with factory.begin() as session:
            await insert_catalog(session, catalog)
    except (IntegrityError, ValueError) as exc:
        msg = "catalog_conflict"
        raise EntityConflictError(msg) from exc
    return [route.route_id for route in catalog.routes]
