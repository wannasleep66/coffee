import asyncio
from collections.abc import Iterator
from datetime import datetime
from secrets import token_hex

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import DatabaseSettings
from app.core.server import setup_server
from app.db.session import make_engine, make_session_factory, open_session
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
from app.modules.trip_plans.repository import TripPlanRepository
from app.modules.trip_plans.seed import build_urban_catalog
from app.modules.trip_plans.service import TripPlanService

TEST_SECRET = token_hex(32)
AUTH_SECRET = token_hex(32)


async def _clear_catalog() -> None:
    engine = make_engine(DatabaseSettings())
    try:
        factory = make_session_factory(engine)
        async with open_session(factory) as session:
            await session.execute(delete(ScheduleEntry))
            await session.execute(delete(Trip))
            await session.execute(delete(Visit))
            await session.execute(delete(RoadEdge))
            await session.execute(delete(RoadNode))
            await session.execute(delete(Direction))
            await session.execute(delete(Stop))
            await session.execute(delete(Route))
    finally:
        await engine.dispose()


async def _seed_catalog() -> None:
    engine = make_engine(DatabaseSettings())
    try:
        factory = make_session_factory(engine)
        async with open_session(factory) as session:
            repo = TripPlanRepository(session=session)
            await repo.replace_catalog(build_urban_catalog())
    finally:
        await engine.dispose()


@pytest.fixture
def empty_catalog_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setenv("CENTRIFUGO_TOKEN_SECRET", TEST_SECRET)
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("CENTRIFUGO_API_KEY", "test")
    asyncio.run(_clear_catalog())
    app = setup_server().config.app
    assert isinstance(app, FastAPI)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def seeded_catalog_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setenv("CENTRIFUGO_TOKEN_SECRET", TEST_SECRET)
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("CENTRIFUGO_API_KEY", "test")
    asyncio.run(_seed_catalog())
    app = setup_server().config.app
    assert isinstance(app, FastAPI)
    with TestClient(app) as client:
        yield client
    asyncio.run(_clear_catalog())


def test_empty_route_catalog(empty_catalog_client: TestClient) -> None:
    response = empty_catalog_client.get("/api/routes")

    assert response.status_code == 200
    assert response.json() == []


def test_urban_route_catalog_lists_routes_once_with_directions(
    seeded_catalog_client: TestClient,
) -> None:
    response = seeded_catalog_client.get("/api/routes")

    assert response.status_code == 200
    routes = response.json()
    route_ids = [r["route_id"] for r in routes]
    assert route_ids == ["r7", "r30"]

    r7 = routes[0]
    assert r7 == {
        "route_id": "r7",
        "name": "№ 7",
        "directions": [
            {
                "direction_id": "d7-loop",
                "from_stop_name": "Вокзал",
                "to_stop_name": "Вокзал",
            }
        ],
    }

    r30 = routes[1]
    assert r30 == {
        "route_id": "r30",
        "name": "№ 30",
        "directions": [
            {
                "direction_id": "d30-outbound",
                "from_stop_name": "Вокзал",
                "to_stop_name": "Медакадемия",
            },
            {
                "direction_id": "d30-inbound",
                "from_stop_name": "Медакадемия",
                "to_stop_name": "Вокзал",
            },
        ],
    }


def test_loop_direction_repeats_stop_with_distinct_visits(
    seeded_catalog_client: TestClient,
) -> None:
    response = seeded_catalog_client.get("/api/directions/d7-loop")

    assert response.status_code == 200
    data = response.json()
    assert data["route_id"] == "r7"
    assert data["direction_id"] == "d7-loop"
    assert data["plan_version"] == "v1"
    assert data["timezone"] == "Asia/Yekaterinburg"
    assert data["geometry"]["type"] == "LineString"
    assert data["geometry"]["coordinates"][0] == (data["geometry"]["coordinates"][-1])

    stop_ids = [s["stop_id"] for s in data["stops"]]
    assert len(stop_ids) == len(set(stop_ids))
    assert "station" in stop_ids

    visits = data["visits"]
    assert len(visits) == 5
    assert visits[0] == {"visit_id": "v7-start", "stop_id": "station"}
    assert visits[-1] == {"visit_id": "v7-finish", "stop_id": "station"}
    assert visits[0]["visit_id"] != visits[-1]["visit_id"]

    assert len(data["trips"]) == 1
    assert data["trips"][0]["trip_id"] == "t101"


def test_bidirectional_urban_route_has_distinct_streets_and_sorted_trips(
    seeded_catalog_client: TestClient,
) -> None:
    out_resp = seeded_catalog_client.get("/api/directions/d30-outbound")
    in_resp = seeded_catalog_client.get("/api/directions/d30-inbound")

    assert out_resp.status_code == 200
    assert in_resp.status_code == 200

    out_data = out_resp.json()
    in_data = in_resp.json()

    assert out_data["geometry"]["coordinates"] != (in_data["geometry"]["coordinates"])
    in_stop_ids = [s["stop_id"] for s in in_data["stops"]]
    out_stop_ids = [s["stop_id"] for s in out_data["stops"]]
    assert "philharmonic" in in_stop_ids
    assert "philharmonic" not in out_stop_ids

    trips = in_data["trips"]
    assert [t["trip_id"] for t in trips] == ["t302", "t303", "t304"]
    assert trips[0]["departure_at"] == trips[1]["departure_at"]


def test_trip_plan_across_midnight_and_estimated_intermediate_stops(
    seeded_catalog_client: TestClient,
) -> None:
    dir_resp = seeded_catalog_client.get("/api/directions/d7-loop")
    plan_resp = seeded_catalog_client.get("/api/trips/t101/plan")

    assert dir_resp.status_code == 200
    assert plan_resp.status_code == 200

    dir_data = dir_resp.json()
    plan_data = plan_resp.json()

    assert plan_data["trip_id"] == "t101"
    assert plan_data["direction_id"] == "d7-loop"
    assert plan_data["plan_version"] == dir_data["plan_version"]

    schedule = plan_data["schedule"]
    assert [item["visit_id"] for item in schedule] == [
        v["visit_id"] for v in dir_data["visits"]
    ]
    assert schedule[0]["event"] == "departure"
    assert schedule[0]["source"] == "published"
    assert all(item["event"] == "arrival" for item in schedule[1:])
    assert schedule[-1]["source"] == "published"

    sources = {item["visit_id"]: item["source"] for item in schedule}
    assert sources["v7-stroitel"] == "published"
    assert sources["v7-square"] == "estimated"

    start_dt = datetime.fromisoformat(schedule[0]["planned_at"])
    finish_dt = datetime.fromisoformat(schedule[-1]["planned_at"])
    assert start_dt.date() < finish_dt.date()


def test_unknown_direction_and_trip_return_404_error_codes(
    empty_catalog_client: TestClient,
) -> None:
    dir_resp = empty_catalog_client.get("/api/directions/unknown-dir")
    assert dir_resp.status_code == 404
    assert dir_resp.json() == {"code": "direction_not_found"}

    net_resp = empty_catalog_client.get("/api/directions/unknown-dir/road-network")
    assert net_resp.status_code == 404
    assert net_resp.json() == {"code": "direction_not_found"}

    detour_resp = empty_catalog_client.get("/api/directions/unknown-dir/detour")
    assert detour_resp.status_code == 404
    assert detour_resp.json() == {"code": "direction_not_found"}

    trip_resp = empty_catalog_client.get("/api/trips/unknown-trip/plan")
    assert trip_resp.status_code == 404
    assert trip_resp.json() == {"code": "trip_not_found"}

    resolved_resp = empty_catalog_client.get("/api/trips/unknown-trip/resolved-plan")
    assert resolved_resp.status_code == 404
    assert resolved_resp.json() == {"code": "trip_not_found"}


def test_road_network_api_and_detour_routing(
    seeded_catalog_client: TestClient,
) -> None:
    net_resp = seeded_catalog_client.get("/api/directions/d7-loop/road-network")
    assert net_resp.status_code == 200
    net_data = net_resp.json()
    assert net_data["direction_id"] == "d7-loop"
    assert net_data["plan_version"] == "v1"
    assert len(net_data["nodes"]) == 5
    on_plan = [e for e in net_data["edges"] if e["on_plan"]]
    off_plan = [e for e in net_data["edges"] if not e["on_plan"]]
    assert len(on_plan) == 4
    assert len(off_plan) == 2

    detour_resp = seeded_catalog_client.get("/api/directions/d7-loop/detour")
    assert detour_resp.status_code == 200
    detour = detour_resp.json()
    assert detour["direction_id"] == "d7-loop"
    assert detour["exit_node_id"] == 101002
    assert detour["rejoin_node_id"] == 101004
    assert detour["bypassed_edge_ids"] == ["e7-plan-2", "e7-plan-3"]
    assert detour["detour_edge_ids"] == ["e7-detour-1", "e7-detour-2"]
    assert detour["full_edge_ids"] == [
        "e7-plan-1",
        "e7-detour-1",
        "e7-detour-2",
        "e7-plan-4",
    ]
    assert detour["detour_length_m"] > 0
    assert detour["full_length_m"] > detour["detour_length_m"]

    explicit_resp = seeded_catalog_client.get(
        "/api/directions/d30-outbound/detour",
        params={"exit_node_id": 101005, "rejoin_node_id": 101007},
    )
    assert explicit_resp.status_code == 200
    explicit = explicit_resp.json()
    assert explicit["bypassed_edge_ids"] == ["e30-out-plan-2", "e30-out-plan-3"]
    assert explicit["detour_edge_ids"] == [
        "e30-out-detour-1",
        "e30-out-detour-2",
    ]

    invalid_resp = seeded_catalog_client.get(
        "/api/directions/d7-loop/detour",
        params={"exit_node_id": 999999, "rejoin_node_id": 101004},
    )
    assert invalid_resp.status_code == 422
    assert invalid_resp.json() == {"code": "invalid_detour_nodes"}


def test_resolved_trip_plan_for_control_modules(
    seeded_catalog_client: TestClient,
) -> None:
    resp = seeded_catalog_client.get("/api/trips/t101/resolved-plan")
    assert resp.status_code == 200
    data = resp.json()
    assert data["trip_id"] == "t101"
    assert data["route_id"] == "r7"
    assert data["direction_id"] == "d7-loop"
    assert data["plan_version"] == "v1"
    assert data["timezone"] == "Asia/Yekaterinburg"
    assert len(data["stops"]) == 4
    assert len(data["visits"]) == 5
    first_visit = data["visits"][0]
    last_visit = data["visits"][-1]
    assert first_visit["position"] == 1
    assert first_visit["stop_id"] == "station"
    assert first_visit["stop_name"] == "Вокзал"
    assert first_visit["event"] == "departure"
    assert last_visit["position"] == 5
    assert last_visit["stop_id"] == "station"
    assert last_visit["event"] == "arrival"
    assert first_visit["visit_id"] != last_visit["visit_id"]


def test_ensure_default_catalog_is_idempotent(
    empty_catalog_client: TestClient,
) -> None:
    async def _run_ensure() -> tuple[bool, bool]:
        engine = make_engine(DatabaseSettings())
        try:
            factory = make_session_factory(engine)
            async with open_session(factory) as session:
                service = TripPlanService(TripPlanRepository(session))
                first = await service.ensure_default_catalog()
            async with open_session(factory) as session:
                service = TripPlanService(TripPlanRepository(session))
                second = await service.ensure_default_catalog()
            return first, second
        finally:
            await engine.dispose()

    seeded_first, seeded_second = asyncio.run(_run_ensure())
    assert seeded_first is True
    assert seeded_second is False

    routes_resp = empty_catalog_client.get("/api/routes")
    assert routes_resp.status_code == 200
    assert len(routes_resp.json()) == 2
    asyncio.run(_clear_catalog())
