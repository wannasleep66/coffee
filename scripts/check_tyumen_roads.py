"""Check the seed against OSM way and node records, online or from API extracts."""

# ruff: noqa: INP001 -- standalone command-line script
import argparse
import json
from collections.abc import Iterator, Sequence
from itertools import batched, pairwise
from math import cos, hypot, radians
from pathlib import Path
from typing import Any
from urllib.request import urlopen

MAX_PLATFORM_DISTANCE_M = 35
CATALOG = Path(__file__).resolve().parents[1] / "app/db/seeds/tyumen_routes.json"


def osm_records(
    paths: Sequence[Path], catalog: dict[str, Any]
) -> Iterator[dict[str, Any]]:
    if paths:
        for path in paths:
            yield from json.loads(path.read_bytes())["elements"]
        return
    ways = {
        way
        for direction in catalog["directions"].values()
        for kind in ("plan", "detour")
        for way, _, _ in direction[kind]
    }
    nodes = set(map(int, catalog["nodes"])) | set(catalog["stop_sources"].values())
    for kind, ids in (("ways", ways), ("nodes", nodes)):
        for batch in batched(sorted(ids), 200, strict=False):
            query = ",".join(map(str, batch))
            url = f"https://api.openstreetmap.org/api/0.6/{kind}.json?{kind}={query}"
            with urlopen(url, timeout=60) as response:
                yield from json.load(response)["elements"]


def check_way(way: dict[str, Any], highway: str, segment: list[int]) -> None:
    tags = way["tags"]
    if tags["highway"].removesuffix("_link") != highway:
        msg = f"Road class mismatch on way {way['id']}"
        raise ValueError(msg)
    default = "yes" if tags.get("junction") == "roundabout" else "no"
    oneway = tags.get("oneway:bus", tags.get("oneway:psv", tags.get("oneway", default)))
    paths = []
    if oneway != "-1":
        paths.append(way["nodes"])
    if oneway not in ("yes", "1", "true"):
        paths.append(way["nodes"][::-1])
    if not segment[1:] or not any(
        path[i : i + len(segment)] == segment
        for path in paths
        for i, node in enumerate(path)
        if node == segment[0]
    ):
        msg = f"Invalid directed node sequence on way {way['id']}: {segment}"
        raise ValueError(msg)


def check_stops(
    catalog: dict[str, Any], osm: dict[tuple[str, int], dict[str, Any]]
) -> None:
    for key, name in catalog["stops"].items():
        stop = osm["node", catalog["stop_sources"][key]]
        tags = stop.get("tags", {})
        lon, lat = catalog["nodes"][key]
        distance_m = 111_200 * hypot(
            (lon - stop["lon"]) * cos(radians(lat)), lat - stop["lat"]
        )
        if (
            tags.get("name") != name
            or (
                tags.get("public_transport") not in {"platform", "stop_position"}
                and tags.get("highway") != "bus_stop"
            )
            or distance_m > MAX_PLATFORM_DISTANCE_M
        ):
            msg = f"Invalid OSM stop reference at road node {key}"
            raise ValueError(msg)


def write_traffic_signals(
    path: Path, catalog: dict[str, Any], osm: dict[tuple[str, int], dict[str, Any]]
) -> None:
    features = []
    for key, coordinates in catalog["nodes"].items():
        tags = osm["node", int(key)].get("tags", {})
        if (
            "traffic_signals" in tags.get("highway", "").split(";")
            and tags.get("traffic_signals") != "pedestrian"
        ):
            features.append(
                {
                    "type": "Feature",
                    "id": int(key),
                    "geometry": {"type": "Point", "coordinates": coordinates},
                    "properties": {},
                }
            )
    collection = {"type": "FeatureCollection", "features": features}
    path.write_text(json.dumps(collection, separators=(",", ":")) + "\n")


def check_catalog(paths: Sequence[Path], traffic_signals: Path | None = None) -> None:
    catalog = json.loads(CATALOG.read_bytes())
    osm = {(e["type"], e["id"]): e for e in osm_records(paths, catalog)}
    for key, coords in catalog["nodes"].items():
        node = osm["node", int(key)]
        if coords != [node["lon"], node["lat"]]:
            msg = f"OSM coordinates differ at node {key}"
            raise ValueError(msg)

    check_stops(catalog, osm)
    for name, direction in catalog["directions"].items():
        for kind in ("plan", "detour"):
            edges = direction[kind]
            if not edges or any(a[2][-1] != b[2][0] for a, b in pairwise(edges)):
                msg = f"Disconnected {kind} in {name}"
                raise ValueError(msg)
            for way_id, highway, segment in edges:
                check_way(osm["way", way_id], highway, segment)
        plan_nodes = [direction["plan"][0][2][0]]
        for _, _, segment in direction["plan"]:
            plan_nodes.extend(segment[1:])
        position = -1
        for node in direction["stops"]:
            position = plan_nodes.index(node, position + 1)
        print(  # noqa: T201 -- CLI output
            f"{name}: {len(direction['plan'])} plan edges, "
            f"{len(direction['detour'])} detour edges"
        )
    if traffic_signals:
        write_traffic_signals(traffic_signals, catalog, osm)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract", nargs="*", type=Path, help="OSM API JSON files")
    parser.add_argument(
        "--traffic-signals", type=Path, help="Write signal nodes as GeoJSON"
    )
    args = parser.parse_args()
    check_catalog(args.extract, args.traffic_signals)
