import heapq
from itertools import pairwise
from math import asin, cos, radians, sin, sqrt

from app.core.errors import DomainValidationError
from app.modules.trip_plans.domain import (
    Coordinate,
    DetourPath,
    DirectionRoadNetwork,
    LineStringGeometry,
    RoadSegment,
)

EARTH_RADIUS_M = 6_371_008.8


def haversine_distance_m(first: Coordinate, second: Coordinate) -> float:
    lon1, lat1 = radians(first[0]), radians(first[1])
    lon2, lat2 = radians(second[0]), radians(second[1])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(min(1.0, sqrt(a)))


def linestring_length_m(geometry: LineStringGeometry) -> float:
    return sum(
        haversine_distance_m(start, end)
        for start, end in pairwise(geometry.coordinates)
    )


def merge_edge_geometries(
    edges: tuple[RoadSegment, ...],
) -> LineStringGeometry:
    merged: list[Coordinate] = []
    for edge in edges:
        for point in edge.geometry.coordinates:
            if not merged or merged[-1] != point:
                merged.append(point)
    return LineStringGeometry(coordinates=tuple(merged))


def _find_shortest_edge_sequence(
    edges: tuple[RoadSegment, ...],
    start_node_id: int,
    target_node_id: int,
    excluded_edge_ids: set[str],
) -> tuple[RoadSegment, ...] | None:
    adjacency: dict[int, list[tuple[float, RoadSegment]]] = {}
    for edge in edges:
        if edge.edge_id in excluded_edge_ids:
            continue
        weight = max(0.1, linestring_length_m(edge.geometry))
        adjacency.setdefault(edge.from_node_id, []).append((weight, edge))

    queue: list[tuple[float, int, int, tuple[RoadSegment, ...]]] = [
        (0.0, 0, start_node_id, ()),
    ]
    best_cost: dict[int, float] = {start_node_id: 0.0}
    tie_breaker = 0

    while queue:
        cost, _, node_id, path = heapq.heappop(queue)
        if node_id == target_node_id and path:
            return path
        if cost > best_cost.get(node_id, float("inf")):
            continue
        for weight, edge in adjacency.get(node_id, []):
            next_node = edge.to_node_id
            next_cost = cost + weight
            if next_cost < best_cost.get(next_node, float("inf")):
                best_cost[next_node] = next_cost
                tie_breaker += 1
                heapq.heappush(
                    queue,
                    (next_cost, tie_breaker, next_node, (*path, edge)),
                )
    return None


def _resolve_default_detour_nodes(
    plan_edges: tuple[RoadSegment, ...],
    off_plan_edges: tuple[RoadSegment, ...],
) -> tuple[int, int]:
    if not off_plan_edges:
        code = "detour_not_available"
        raise DomainValidationError(code)

    exit_node_id = off_plan_edges[0].from_node_id
    plan_nodes = [plan_edges[0].from_node_id] + [e.to_node_id for e in plan_edges]
    if exit_node_id not in plan_nodes:
        code = "invalid_detour_nodes"
        raise DomainValidationError(code)

    exit_idx = plan_nodes.index(exit_node_id)
    for candidate_node in plan_nodes[exit_idx + 1 :]:
        candidate_seq = _find_shortest_edge_sequence(
            edges=off_plan_edges,
            start_node_id=exit_node_id,
            target_node_id=candidate_node,
            excluded_edge_ids=set(),
        )
        if candidate_seq is not None:
            return exit_node_id, candidate_node

    code = "detour_not_available"
    raise DomainValidationError(code)


def _locate_plan_span(
    plan_edges: tuple[RoadSegment, ...],
    exit_node_id: int,
    rejoin_node_id: int,
) -> tuple[int, int]:
    start_index: int | None = None
    for idx, edge in enumerate(plan_edges):
        if start_index is None and edge.from_node_id == exit_node_id:
            start_index = idx
        if start_index is not None and edge.to_node_id == rejoin_node_id:
            return start_index, idx

    code = "invalid_detour_nodes"
    raise DomainValidationError(code)


def build_detour_path(
    network: DirectionRoadNetwork,
    exit_node_id: int | None = None,
    rejoin_node_id: int | None = None,
) -> DetourPath:
    plan_edges = tuple(edge for edge in network.edges if edge.on_plan)
    if not plan_edges:
        code = "detour_not_available"
        raise DomainValidationError(code)

    off_plan_edges = tuple(edge for edge in network.edges if not edge.on_plan)
    if exit_node_id is None and rejoin_node_id is None:
        exit_node_id, rejoin_node_id = _resolve_default_detour_nodes(
            plan_edges=plan_edges,
            off_plan_edges=off_plan_edges,
        )
    elif exit_node_id is None or rejoin_node_id is None:
        code = "invalid_detour_nodes"
        raise DomainValidationError(code)

    start_index, end_index = _locate_plan_span(
        plan_edges=plan_edges,
        exit_node_id=exit_node_id,
        rejoin_node_id=rejoin_node_id,
    )
    bypassed_edges = plan_edges[start_index : end_index + 1]
    excluded_ids = {edge.edge_id for edge in bypassed_edges}

    detour_edges = _find_shortest_edge_sequence(
        edges=off_plan_edges,
        start_node_id=exit_node_id,
        target_node_id=rejoin_node_id,
        excluded_edge_ids=excluded_ids,
    ) or _find_shortest_edge_sequence(
        edges=network.edges,
        start_node_id=exit_node_id,
        target_node_id=rejoin_node_id,
        excluded_edge_ids=excluded_ids,
    )
    if detour_edges is None:
        code = "detour_not_available"
        raise DomainValidationError(code)

    full_edges = (
        *plan_edges[:start_index],
        *detour_edges,
        *plan_edges[end_index + 1 :],
    )
    detour_geometry = merge_edge_geometries(detour_edges)
    full_geometry = merge_edge_geometries(full_edges)

    return DetourPath(
        direction_id=network.direction_id,
        plan_version=network.plan_version,
        exit_node_id=exit_node_id,
        rejoin_node_id=rejoin_node_id,
        bypassed_edge_ids=tuple(e.edge_id for e in bypassed_edges),
        detour_edge_ids=tuple(e.edge_id for e in detour_edges),
        full_edge_ids=tuple(e.edge_id for e in full_edges),
        detour_geometry=detour_geometry,
        full_geometry=full_geometry,
        detour_length_m=round(linestring_length_m(detour_geometry), 2),
        full_length_m=round(linestring_length_m(full_geometry), 2),
    )
