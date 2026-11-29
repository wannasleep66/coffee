import asyncio
import csv
import json
from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from io import StringIO
from itertools import groupby, pairwise
from math import cos, hypot, radians
from os import getenv
from pathlib import Path
from secrets import token_hex
from threading import Event
from time import monotonic, sleep
from typing import Any, Literal

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ConnectError
from httpx2 import Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from websockets.sync.client import ClientConnection, connect

from app.core.config import DatabaseSettings
from app.core.server import setup_server
from app.db.seeds import SEEDS, Seed, apply_seed
from app.db.seeds.trip_plans import (
    _build_osm_catalog,
    build_urban_catalog,
    insert_catalog,
)
from app.db.session import make_engine, make_session_factory, open_session
from app.modules.realtime.events import RealtimeEvent, RunUpdated
from app.modules.realtime.transport import RealtimeTransport
from app.modules.runs.domain import Observation
from app.modules.runs.models import ImportedRunRow, SimulationRunRow, SimulationTripRow
from app.modules.runs.simulation import (
    GpsPoint,
    ReferenceSample,
    SimulationEvent,
    SimulationRun,
    SimulationTick,
    TripFinished,
    TripStarted,
)
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.simulator.stream import Simulator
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

TEST_SECRET = token_hex(32)
AUTH_SECRET = token_hex(32)


def _session_headers() -> dict[str, str]:
    access = jwt.encode(
        {"sub": "admin", "exp": datetime.now(UTC) + timedelta(hours=1)},
        AUTH_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {access}"}


@dataclass
class SimulationClient:
    http: TestClient
    run_ids: set[str] = field(default_factory=set)

    def start(self, settings: dict[str, object], key: str | None = None) -> Response:
        response = self.http.post(
            "/api/runs",
            json=settings,
            headers={"Idempotency-Key": key} if key is not None else None,
        )
        if response.status_code == 201:
            self.run_ids.add(response.json()["run_id"])
        return response


async def _clear_simulation_runs(run_ids: set[str]) -> None:
    engine = make_engine(DatabaseSettings())
    try:
        async with open_session(make_session_factory(engine)) as session:
            await session.execute(
                delete(SimulationRunRow).where(SimulationRunRow.run_id.in_(run_ids))
            )
    finally:
        await engine.dispose()


@pytest.fixture
def simulation_client(
    seeded_catalog_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Iterator[SimulationClient]:
    if not getattr(request, "param", False):
        monkeypatch.setattr("app.modules.runs.worker._PLAYBACK_RATE", 1200)
    client = SimulationClient(seeded_catalog_client)
    yield client
    for run_id in client.run_ids:
        client.http.patch(f"/api/runs/{run_id}", json={"state": "stopped"})
    if client.run_ids:
        asyncio.run(_clear_simulation_runs(client.run_ids))


@pytest.fixture
def simulation_settings() -> dict[str, object]:
    return {
        "assignments": [
            {"bus_id": bus_id, "trip_id": "t101", "plan_version": "v1"}
            for bus_id in ("b1", "b2")
        ],
        "motion": {
            "gps_interval_s": 5,
            "max_speed_mps": 12,
            "acceleration_mps2": 1,
            "braking_mps2": 1.5,
            "dwell_s": 15,
            "speed_variation_mps": 0.5,
            "gps_jitter_m": 0,
        },
        "rules": {**IMPORT_RULES, "fail_on_schedule_violation": False},
        "random_events": False,
        "scenario": [
            {
                "scenario_id": "no-signal",
                "bus_id": "b2",
                "kind": "gps_loss",
                "offset_s": 0,
                "duration_s": 3600,
            }
        ],
    }


def _wait_for_run(client: TestClient, location: str, state: str) -> Response:
    deadline = monotonic() + 15
    while True:
        run = client.get(location)
        assert run.status_code == 200
        if run.json()["state"] == state:
            return run
        assert run.json()["state"] == "running", run.json()
        assert monotonic() < deadline, run.json()
        sleep(0.03)


def _check_no_gps_comparison(
    client: TestClient, trip_url: str, report: Response
) -> None:
    response = client.get(f"{trip_url}/comparison")
    assert response.status_code == 200
    comparison = response.json()
    report_data = report.json()
    assert comparison["observed"] == report_data["decision"]
    assert comparison["reference"]["verdict"] == "pass"
    assert comparison["missing_observation_visit_ids"] == [
        visit["visit_id"] for visit in report_data["stops"]["visits"]
    ]
    assert [match["status"] for match in comparison["matches"]] == ["matched"]


def test_run_generates_fresh_random_events_and_respects_opt_out(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    key = token_hex(16)
    del simulation_settings["random_events"]
    created = simulation_client.start(simulation_settings, key)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    run = client.get(location).json()
    assert run["settings"]["random_events"] is True
    assert run["settings"]["scenario"] == simulation_settings["scenario"]
    generated = run["generated_scenario"]
    assert {event["bus_id"] for event in generated} == {"b1", "b2"}
    replay = simulation_client.start(simulation_settings, key)
    assert replay.headers["Location"] == location
    assert client.get(location).json()["generated_scenario"] == generated

    repeated = simulation_client.start({"source_run_id": run["run_id"]})
    assert repeated.status_code == 201, repeated.text
    new_run = client.get(repeated.headers["Location"]).json()
    assert new_run["settings"] == run["settings"]
    assert new_run["generated_scenario"] != generated

    without = simulation_client.start({**simulation_settings, "random_events": False})
    assert without.status_code == 201, without.text
    no_events = client.get(without.headers["Location"]).json()
    assert no_events["settings"]["scenario"] == simulation_settings["scenario"]
    assert no_events["generated_scenario"] == []
    repeated_without = simulation_client.start({"source_run_id": no_events["run_id"]})
    assert repeated_without.status_code == 201, repeated_without.text
    repeated_detail = client.get(repeated_without.headers["Location"]).json()
    assert repeated_detail["generated_scenario"] == []

    _wait_for_run(client, location, "completed")
    reference = client.get(f"{location}/datasets/reference-events")
    assert reference.status_code == 200, reference.text
    recorded_ids = {event["scenario_id"] for event in reference.json()}
    assert {
        event["scenario_id"] for event in generated if event["bus_id"] == "b1"
    } <= recorded_ids
    archive = client.get("/api/runs", params={"scenario_kind": "traffic"}).json()
    assert run["run_id"] in {item["run_id"] for item in archive["items"]}


@pytest.mark.parametrize("simulation_client", [True], indirect=True)
def test_live_simulation_records_eleven_seconds_in_realtime(
    simulation_client: SimulationClient,
    simulation_settings: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def short_trip(
        _simulator: Simulator, run: SimulationRun
    ) -> Iterator[SimulationTick]:
        (trip,) = run.trips
        assignment = trip.assignment
        trip_id = assignment.run_trip_id
        first = assignment.plan.visits[0]
        started = first.planned_at
        for second in range(12):
            at = started + timedelta(seconds=second)
            point = Observation(at, first.coordinates, 0, None)
            events: list[SimulationEvent] = []
            if second == 0:
                events.append(TripStarted(trip_id, started))
            events.append(GpsPoint(trip_id, assignment.bus_id, second + 1, point))
            if second == 11:
                events.append(TripFinished(trip_id, at, 12))
            yield SimulationTick(at, tuple(events))

    monkeypatch.setattr(Simulator, "ticks", short_trip)
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    client = simulation_client.http
    started = monotonic()
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    deadline = monotonic() + 3
    initial = client.get(location).json()
    while not initial["recorded_to"]:
        assert monotonic() < deadline
        sleep(0.02)
        initial = client.get(location).json()
    assert initial["state"] == "running"
    assert datetime.fromisoformat(initial["recorded_to"]) - datetime.fromisoformat(
        initial["recorded_from"]
    ) <= timedelta(seconds=1)
    deadline = monotonic() + 3
    later = initial
    while later["recorded_to"] == initial["recorded_to"]:
        assert monotonic() < deadline, later
        sleep(0.02)
        later = client.get(location).json()
    assert later["state"] == "running"
    assert datetime.fromisoformat(later["recorded_to"]) - datetime.fromisoformat(
        initial["recorded_to"]
    ) <= timedelta(seconds=2)
    completed = _wait_for_run(client, location, "completed").json()
    assert monotonic() - started >= 11
    assert (
        datetime.fromisoformat(completed["recorded_to"])
        - datetime.fromisoformat(completed["recorded_from"])
    ) == timedelta(seconds=11)


@pytest.mark.parametrize("simulation_client", [True], indirect=True)
def test_live_gps_points_are_visible_between_seconds(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    motion = simulation_settings["motion"]
    assert isinstance(motion, dict)
    motion["gps_interval_s"] = 0.25
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]

    observed: dict[int, datetime] = {}
    deadline = monotonic() + 5
    while monotonic() < deadline:
        bus = _get_live(simulation_client.http, location)["buses"][0]
        if point := bus["last_point"]:
            observed[point["seq"]] = datetime.fromisoformat(point["observed_at"])
            if point["seq"] >= 5:
                break
        sleep(0.02)
    assert list(observed) == [1, 2, 3, 4, 5]
    assert all(
        b - a == timedelta(milliseconds=250) for a, b in pairwise(observed.values())
    )


def _check_departure_and_dwell(points: list[dict[str, Any]]) -> None:
    first, moving = points[:2]
    assert first["seq"] == 1
    assert first["speed_mps"] == 0
    assert moving["speed_mps"] > 0
    assert moving["coordinates"] != first["coordinates"]
    assert datetime.fromisoformat(moving["observed_at"]) - datetime.fromisoformat(
        first["observed_at"]
    ) == timedelta(seconds=5)
    # With 5 s GPS and 15 s dwell, at least three fixes coincide at a later stop.
    groups = groupby(points, key=lambda point: point["coordinates"])
    consecutive_fixes = [len(list(fixes)) for _, fixes in groups]
    assert any(count >= 3 for count in consecutive_fixes[1:-1])


def test_simulation_records_two_buses_and_completes_without_gps_for_one(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    key = token_hex(16)
    created = simulation_client.start(simulation_settings, key)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    assert created.json()["state"] == "running"
    assignments = created.json()["assignments"]
    assert [trip["bus_id"] for trip in assignments] == ["b1", "b2"]
    assert all(trip["state"] == "scheduled" for trip in assignments)
    assert len({trip["run_trip_id"] for trip in assignments}) == 2

    completed = _wait_for_run(client, location, "completed").json()
    assert completed["source"] == "simulation"
    assert completed["settings"] == simulation_settings
    assert completed["recorded_from"] < completed["recorded_to"]
    live = _get_live(client, location)
    assert live["summary"]["passed"] == live["summary"]["failed"] == 1
    assert live["summary"]["buses_on_line"] == 0
    assert {bus["connection"] for bus in live["buses"]} == {"finished"}
    for trip in assignments:
        report = client.get(f"{location}/trips/{trip['run_trip_id']}/report")
        assert report.status_code == 200
        data = report.json()
        assert data["state"] == "completed"
        assert datetime.fromisoformat(data["actual_start"]) == datetime.fromisoformat(
            data["planned_start"]
        )
        assert data["actual_start"] < data["actual_end"]
        assert data["reference_verdict"] == "pass"
        if trip["bus_id"] == "b2":
            assert data["observed_from"] is data["observed_to"] is None
            assert data["decision"]["verdict"] == "fail"
            _check_no_gps_comparison(
                client, f"{location}/trips/{trip['run_trip_id']}", report
            )
        else:
            assert data["observed_from"] < data["observed_to"]
            assert data["decision"]["verdict"] == "pass"

    history = client.get(
        f"{location}/history",
        params={"from": completed["recorded_from"], "to": completed["recorded_to"]},
    )
    assert history.status_code == 200, history.text
    trips_by_bus = {trip["bus_id"]: trip for trip in history.json()["trips"]}
    _check_departure_and_dwell(trips_by_bus["b1"]["points"])
    assert trips_by_bus["b2"]["points"] == []
    assert trips_by_bus["b2"]["gaps"]

    replay = simulation_client.start(simulation_settings, key)
    assert replay.status_code == 201
    assert replay.headers["Location"] == location
    assert replay.json() == created.json()
    conflict = simulation_client.start({**simulation_settings, "scenario": []}, key)
    assert conflict.status_code == 409
    assert conflict.json() == {"code": "idempotency_conflict"}
    stop = client.patch(location, json={"state": "stopped"})
    assert stop.status_code == 409
    assert stop.json() == {"code": "run_state_conflict"}


def test_duplicate_trip_assignments_shift_all_visits_by_route_headway(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    departures = [("t101", 0), ("t301", 0), ("t101", 12), ("t301", 22), ("t101", 24)]
    simulation_settings["assignments"] = [
        {"bus_id": f"bus-{i}", "trip_id": trip_id, "plan_version": "v1"}
        for i, (trip_id, _) in enumerate(departures)
    ]
    simulation_settings["scenario"] = []
    started = simulation_client.start(simulation_settings)
    assert started.status_code == 201, started.text
    for trip, (trip_id, minutes) in zip(
        started.json()["assignments"], departures, strict=True
    ):
        plan = client.get(
            f"{started.headers['Location']}/trips/{trip['run_trip_id']}/plan"
        ).json()
        base = client.get(f"/api/trips/{trip_id}/resolved-plan").json()
        assert datetime.fromisoformat(plan["departure_at"]) == (
            datetime.fromisoformat(base["departure_at"]) + timedelta(minutes=minutes)
        )
        for snapshot, original in zip(plan["visits"], base["visits"], strict=True):
            assert datetime.fromisoformat(snapshot["planned_at"]) == (
                datetime.fromisoformat(original["planned_at"])
                + timedelta(minutes=minutes)
            )


def test_loop_repeats_until_stopped_and_saves_each_lap(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    simulation_settings["assignments"] = [
        {
            "bus_id": "b1",
            "trip_id": "t101",
            "plan_version": "v1",
            "repeat_forever": True,
        }
    ]
    simulation_settings["scenario"] = []
    key = token_hex(16)
    started = simulation_client.start(simulation_settings, key)
    assert started.status_code == 201, started.text
    location = started.headers["Location"]
    assert started.json()["assignments"][0]["lap"] == 1

    deadline = monotonic() + 15
    while True:
        detail = client.get(location).json()
        assert detail["state"] == "running", detail
        trips = detail["assignments"]
        if len(trips) >= 3:
            break
        assert monotonic() < deadline, detail
        sleep(0.03)
    assert detail["bus_count"] == 1
    first, second, *_ = trips
    assert (first["lap"], second["lap"]) == (1, 2)
    assert first["state"] == second["state"] == "completed"
    assert first["run_trip_id"] != second["run_trip_id"]
    first_report = client.get(f"{location}/trips/{first['run_trip_id']}/report").json()
    second_report = client.get(
        f"{location}/trips/{second['run_trip_id']}/report"
    ).json()
    assert first_report["decision"]
    assert second_report["decision"]
    assert first_report["actual_end"] == second_report["actual_start"]
    assert datetime.fromisoformat(
        first_report["planned_start"]
    ) < datetime.fromisoformat(second_report["planned_start"])

    stopped = client.patch(location, json={"state": "stopped"})
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["state"] == "stopped"
    assert stopped.json()["assignments"][-1]["state"] == "interrupted"
    archived = client.get("/api/runs", params={"bus_count": 1}).json()
    assert detail["run_id"] in {run["run_id"] for run in archived["items"]}
    replayed = simulation_client.start(simulation_settings, key)
    assert replayed.json() == started.json()
    repeated = simulation_client.start({"source_run_id": detail["run_id"]})
    assert repeated.status_code == 201, repeated.text
    assert [trip["lap"] for trip in repeated.json()["assignments"]] == [1]


def test_loop_repeat_requires_closed_route(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    simulation_settings["assignments"] = [
        {
            "bus_id": "b1",
            "trip_id": "t301",
            "plan_version": "v1",
            "repeat_forever": True,
        }
    ]
    simulation_settings["scenario"] = []
    response = simulation_client.start(simulation_settings)
    assert response.status_code == 422
    assert response.json() == {"code": "route_not_closed"}


def test_run_keeps_motion_and_gps_scenarios_for_each_bus(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    simulation_settings["scenario"] = [
        {
            "scenario_id": "jam",
            "bus_id": "b1",
            "kind": "traffic",
            "offset_s": 5,
            "duration_s": 8,
            "speed_factor": 0.25,
        },
        {
            "scenario_id": "ahead",
            "bus_id": "b1",
            "kind": "early",
            "visit_id": "v7-finish",
            "advance_s": 12,
        },
        {
            "scenario_id": "gap",
            "bus_id": "b1",
            "kind": "gps_loss",
            "offset_s": 8,
            "duration_s": 11,
        },
        {
            "scenario_id": "behind",
            "bus_id": "b2",
            "kind": "late",
            "visit_id": "v7-stroitel",
            "delay_s": 45,
        },
        {
            "scenario_id": "bypass",
            "bus_id": "b2",
            "kind": "detour",
            "exit_node_id": 101002,
            "rejoin_node_id": 101004,
        },
        {
            "scenario_id": "noise",
            "bus_id": "b2",
            "kind": "gps_noise",
            "offset_s": 20,
            "duration_s": 5,
            "max_offset_m": 16,
        },
        {
            "scenario_id": "jump",
            "bus_id": "b2",
            "kind": "gps_outlier",
            "offset_s": 2,
            "offset_m": 150,
        },
    ]
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    saved = simulation_client.http.get(created.headers["Location"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"] == simulation_settings
    location = created.headers["Location"]
    _wait_for_run(simulation_client.http, location, "completed")
    references = simulation_client.http.get(f"{location}/datasets/reference-events")
    assert references.status_code == 200
    recorded = {
        (event["scenario_id"], event["bus_id"], event["kind"])
        for event in references.json()
    }
    for event in saved.json()["settings"]["scenario"]:
        assert (event["scenario_id"], event["bus_id"], event["kind"]) in recorded


@pytest.mark.parametrize("simulation_client", [True], indirect=True)
def test_simulation_stop_is_repeatable_and_keeps_recorded_plan(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    simulation_settings["scenario"] = [
        {"scenario_id": "bypass", "bus_id": "b1", "kind": "detour"}
    ]
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    deadline = monotonic() + 5
    while client.get(location).json()["recorded_from"] is None:
        assert monotonic() < deadline
        sleep(0.01)
    filters = {"run_id": created.json()["run_id"], "limit": 1}
    totals = client.get("/api/analytics", params=filters).json()["totals"]
    assert (totals["runs"], totals["trips"], totals["interrupted"]) == (1, 2, 0)
    stopped = client.patch(location, json={"state": "stopped"})
    assert stopped.status_code == 200
    data = stopped.json()
    assert data["state"] == "stopped"
    totals = client.get("/api/analytics", params=filters).json()["totals"]
    assert (totals["runs"], totals["trips"], totals["interrupted"]) == (1, 2, 2)
    assert totals["completed"] == 0
    assert data["settings"] == simulation_settings
    assert data["recorded_from"] is not None
    live = _get_live(client, location)
    assert live["summary"]["state"] == "stopped"
    assert live["summary"]["buses_on_line"] == 0
    assert {bus["connection"] for bus in live["buses"]} == {"finished"}
    asyncio.run(_clear_catalog())
    assert client.patch(location, json={"state": "stopped"}).json() == data
    assert _get_live(client, location) == live
    for trip in data["assignments"]:
        assert trip["state"] == "interrupted"
        trip_url = f"{location}/trips/{trip['run_trip_id']}"
        assert client.get(f"{trip_url}/plan").json()["plan_version"] == "v1"
        report = client.get(f"{trip_url}/report").json()
        assert report["decision"] is None
        if trip["bus_id"] == "b1":
            assert report["actual_start"] is not None
            assert report["observed_from"] is not None
        else:
            assert report["actual_start"] is None
            assert report["observed_from"] is None


def test_stop_visits_compare_buses_and_keep_repeated_visits(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201
    location = created.headers["Location"]
    _wait_for_run(client, location, "completed")

    response = client.get(f"{location}/stops/station/visits")
    assert response.status_code == 200
    passages = response.json()
    assert [(p["bus_id"], p["visit"]["visit_id"]) for p in passages] == [
        ("b1", "v7-start"),
        ("b2", "v7-start"),
        ("b1", "v7-finish"),
        ("b2", "v7-finish"),
    ]
    for assignment in created.json()["assignments"]:
        bus_passages = [p for p in passages if p["bus_id"] == assignment["bus_id"]]
        run_trip_id = assignment["run_trip_id"]
        report = client.get(f"{location}/trips/{run_trip_id}/report")
        assert report.status_code == 200
        visits = [
            visit
            for visit in report.json()["stops"]["visits"]
            if visit["stop_id"] == "station"
        ]
        identity = {key: value for key, value in assignment.items() if key != "state"}
        assert bus_passages == [{**identity, "visit": visit} for visit in visits]
        assert visits[0]["planned_at"] < visits[1]["planned_at"]
        for visit in visits:
            if assignment["bus_id"] == "b1":
                assert visit["status"] == "confirmed"
                assert (
                    visit["delta_s"]
                    == (
                        datetime.fromisoformat(visit["observed_at"])
                        - datetime.fromisoformat(visit["planned_at"])
                    ).total_seconds()
                )
            else:
                assert visit["status"] == "unconfirmed"
                assert visit["observed_at"] is visit["delta_s"] is None

    empty = client.get(f"{location}/stops/missing/visits")
    assert empty.status_code == 200
    assert empty.json() == []
    missing = client.get("/api/runs/missing/stops/station/visits")
    assert missing.status_code == 404
    assert missing.json() == {"code": "run_not_found"}


def test_series_rejects_trip_from_another_run(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    first = simulation_client.start(simulation_settings)
    second = simulation_client.start(simulation_settings)
    assert first.status_code == second.status_code == 201
    trip = first.json()["assignments"][0]
    url = f"{second.headers['Location']}/trips/{trip['run_trip_id']}/series"

    response = simulation_client.http.get(url)

    assert response.status_code == 404
    assert response.json() == {"code": "run_trip_not_found"}

    for url in (
        "/api/runs/%00/stops/station/visits",
        f"{second.headers['Location']}/stops/%00/visits",
        f"{second.headers['Location']}/trips/%00/series",
    ):
        assert simulation_client.http.get(url).status_code == 422


@pytest.fixture
def controlled_deviation(
    simulation_settings: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> tuple[Event, Event, Event]:
    release_start = Event()
    advance_clock = Event()
    release_return = Event()

    def ticks(_simulator: Simulator, run: SimulationRun) -> Iterator[SimulationTick]:
        (trip,) = run.trips
        assignment = trip.assignment
        trip_id, bus_id = assignment.run_trip_id, assignment.bus_id
        first = assignment.plan.visits[0]
        start = first.planned_at
        while not release_start.is_set():
            yield SimulationTick(start, ())
        return_to = first.coordinates
        observations: tuple[tuple[float, float], ...] = (
            first.coordinates,
            (66, 58),
            (66, 58),
        )
        if getattr(request, "param", False):
            (lon, lat), (end_lon, end_lat), *_ = assignment.plan.geometry.coordinates
            lon_scale = 111195 * cos(radians(lat))
            dx = (end_lon - lon) * lon_scale
            dy = (end_lat - lat) * 111195
            length = hypot(dx, dy)
            observations = tuple(
                (
                    lon + (end_lon - lon) * fraction + dy * offset / length / lon_scale,
                    lat + (end_lat - lat) * fraction - dx * offset / length / 111195,
                )
                for fraction, offset in ((0.3, 0), (0.4, 80), (0.5, 55))
            )
            return_to = (lon + (end_lon - lon) * 0.6, lat + (end_lat - lat) * 0.6)
        points: list[GpsPoint] = []
        for seq, coordinates in enumerate(observations, start=1):
            at = start + timedelta(seconds=seq)
            point = Observation(at, coordinates, 2, None)
            points.append(GpsPoint(trip_id, bus_id, seq, point))
        last_observed = start + timedelta(seconds=len(observations))
        yield SimulationTick(last_observed, (TripStarted(trip_id, start), *points))
        while not release_return.is_set():
            now = (
                last_observed + timedelta(minutes=2)
                if advance_clock.is_set()
                else last_observed
            )
            yield SimulationTick(now, ())
        end = last_observed + timedelta(seconds=121 if advance_clock.is_set() else 1)
        point = Observation(end, return_to, 2, None)
        yield SimulationTick(
            end, (GpsPoint(trip_id, bus_id, 4, point), TripFinished(trip_id, end, 4))
        )

    monkeypatch.setattr(Simulator, "ticks", ticks)
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    return release_start, advance_clock, release_return


@pytest.mark.parametrize("controlled_deviation", [False, True], indirect=True)
def test_series_keeps_episode_id_when_simulation_records_return(
    simulation_client: SimulationClient,
    simulation_settings: dict[str, object],
    controlled_deviation: tuple[Event, Event, Event],
) -> None:
    release_start, _, release_return = controlled_deviation
    client = simulation_client.http
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201
    location = created.headers["Location"]
    (assignment,) = created.json()["assignments"]
    trip_url = f"{location}/trips/{assignment['run_trip_id']}"
    try:
        scheduled = client.get(f"{trip_url}/series")
        assert scheduled.status_code == 200
        assert scheduled.json()["distances"] == []
        assert {visit["status"] for visit in scheduled.json()["visits"]} == {"pending"}
        release_start.set()

        deadline = monotonic() + 5
        series = client.get(f"{trip_url}/series")
        assert series.status_code == 200
        while not series.json()["episodes"]:
            assert monotonic() < deadline
            sleep(0.01)
            series = client.get(f"{trip_url}/series")
            assert series.status_code == 200
        (during_recording,) = series.json()["episodes"]
        assert during_recording["ended_at"] is None
        assert during_recording["duration_s"] is None
        assert during_recording["end_reason"] is None
        report = client.get(f"{trip_url}/report")
        assert report.status_code == 200
        assert report.json()["episodes"] == [during_recording]
    finally:
        release_start.set()
        release_return.set()

    _wait_for_run(client, location, "completed")
    report = client.get(f"{trip_url}/report")
    assert report.status_code == 200
    (closed,) = report.json()["episodes"]
    assert closed["end_reason"] == "returned"
    assert closed["event_id"] == during_recording["event_id"]


def _get_live(client: TestClient, location: str) -> dict[str, Any]:
    response = client.get(f"{location}/live")
    assert response.status_code == 200, response.text
    snapshot: dict[str, Any] = response.json()
    return snapshot


def _check_public_summary(client: TestClient, snapshot: dict[str, Any]) -> None:
    request = client.build_request("GET", "/api/public/summary")
    del request.headers["Authorization"]
    public = client.send(request)
    assert public.status_code == 200
    bus = snapshot["buses"][0]
    assert public.json()["buses"] == [
        {
            "bus_id": bus["bus_id"],
            "coordinates": bus["last_point"]["coordinates"],
            "connection": bus["connection"],
        }
    ]
    (line,) = public.json()["route_lines"]
    assert line["type"] == "LineString"
    assert len(line["coordinates"]) >= 2
    assert public.json()["bus_count"] == 1
    assert public.json()["open_deviations"] == snapshot["summary"]["open_deviations"]
    assert public.json()["recent_events"][0]["bus_id"] == snapshot["buses"][0]["bus_id"]


def _wait_for_connection(
    client: TestClient, location: str, connection: str
) -> dict[str, Any]:
    deadline = monotonic() + 5
    while True:
        snapshot = _get_live(client, location)
        if snapshot["buses"][0]["connection"] == connection:
            return snapshot
        assert monotonic() < deadline, snapshot
        sleep(0.01)


@contextmanager
def _live_subscription(
    client: TestClient, run_id: str
) -> Iterator[ClientConnection | None]:
    if not getenv("COFFEE_TEST_CENTRIFUGO_TOKEN_SECRET"):
        yield None
        return
    access = jwt.encode(
        {"sub": "dispatcher", "exp": datetime.now(UTC) + timedelta(minutes=2)},
        AUTH_SECRET,
        algorithm="HS256",
    )
    token = client.post(
        "/api/realtime/subscription", headers={"Authorization": f"Bearer {access}"}
    )
    assert token.status_code == 200, token.text
    with connect("ws://localhost:18001/connection/websocket") as socket:
        socket.send(json.dumps({"id": 1, "connect": token.json()}))
        assert "connect" in json.loads(socket.recv(timeout=3))
        socket.send(
            json.dumps({"id": 2, "subscribe": {"channel": f"public:run_{run_id}"}})
        )
        assert "subscribe" in json.loads(socket.recv(timeout=3))
        yield socket


def _publications(socket: ClientConnection, run_id: str) -> Iterator[dict[str, Any]]:
    while True:
        frame = socket.recv(timeout=3)
        for line in frame.splitlines():
            reply = json.loads(line)
            if not reply:
                socket.send("{}")
                continue
            assert reply["push"]["channel"] == f"public:run_{run_id}"
            yield reply["push"]["pub"]["data"]


def _check_open_publications(
    socket: ClientConnection, run_id: str, snapshot: dict[str, Any]
) -> None:
    revisions: list[int] = []
    published: set[str] = set()
    for event in _publications(socket, run_id):
        payload = event["payload"]
        revisions.append(payload["revision"])
        published.add(event["type"])
        if event["type"] == "episode_updated":
            assert payload["episode"] == snapshot["open_episodes"][0]["episode"]
        if revisions[-1] == snapshot["revision"]:
            break
    assert revisions
    assert revisions == list(range(revisions[0], snapshot["revision"] + 1))
    assert {
        "episode_updated",
        "gps_point",
        "visit_updated",
        "trip_updated",
    } <= published


def _check_closed_publications(
    socket: ClientConnection,
    run_id: str,
    closed: dict[str, Any],
    missed_revision: int,
    recovered_revision: int,
) -> None:
    revisions: list[int] = []
    trip_completed = False
    episode_closed = False
    for event in _publications(socket, run_id):
        payload = event["payload"]
        revisions.append(payload["revision"])
        if event["type"] == "trip_updated":
            trip_completed = payload["state"] == "completed"
        if event["type"] == "episode_updated":
            episode_closed = payload["episode"]["event_id"] == closed["event_id"]
            assert payload["episode"]["ended_at"] == closed["ended_at"]
        if event["type"] == "run_updated" and payload["state"] == "completed":
            break
    assert trip_completed
    assert episode_closed
    assert revisions[0] > missed_revision + 1
    assert revisions == list(range(revisions[0], recovered_revision + 1))


def _fail_terminal_once(monkeypatch: pytest.MonkeyPatch, run_id: str) -> Event:
    failed_publication = Event()
    publish = RealtimeTransport.publish

    async def fail_terminal_once(
        transport: RealtimeTransport, channel: str, event: RealtimeEvent
    ) -> None:
        if (
            isinstance(event, RunUpdated)
            and event.payload.run_id == run_id
            and event.payload.state == "completed"
            and not failed_publication.is_set()
        ):
            failed_publication.set()
            msg = "Simulated connection failure"
            raise ConnectError(msg)
        await publish(transport, channel, event)

    monkeypatch.setattr(RealtimeTransport, "publish", fail_terminal_once)
    return failed_publication


def _check_lost_snapshot(
    online: dict[str, Any], lost: dict[str, Any]
) -> tuple[str, str]:
    assert lost["summary"]["simulation_at"] > online["summary"]["simulation_at"]
    assert lost["revision"] > online["revision"]
    assert lost["buses"][0]["last_point"] == online["buses"][0]["last_point"]
    assert lost["summary"]["passed"] == lost["summary"]["failed"] == 0
    assert lost["summary"]["open_deviations"] == 1
    (opened,) = lost["open_episodes"]
    (gap,) = [
        event
        for event in lost["summary"]["recent_events"]
        if event["kind"] == "gps_gap"
    ]
    assert gap["started_at"] == lost["buses"][0]["last_point"]["observed_at"]
    assert gap["ended_at"] is None
    (event,) = [
        event
        for event in lost["summary"]["recent_events"]
        if event["kind"] == "deviation"
    ]
    assert event["event_id"] == opened["episode"]["event_id"]
    assert event["bus_id"] == "b1"
    assert event["run_trip_id"] == opened["run_trip_id"]
    assert event["started_at"] == opened["episode"]["started_at"]
    assert event["ended_at"] is None
    event_id: str = event["event_id"]
    gap_id: str = gap["event_id"]
    return event_id, gap_id


def test_live_run_recovers_after_gps_gap_and_updates_the_same_episode(
    simulation_client: SimulationClient,
    simulation_settings: dict[str, object],
    controlled_deviation: tuple[Event, Event, Event],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release_start, advance_clock, release_return = controlled_deviation
    client = simulation_client.http
    unknown = client.get("/api/runs/unknown/live")
    assert unknown.status_code == 404
    assert unknown.json() == {"code": "run_not_found"}
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    run_id = created.json()["run_id"]
    location = created.headers["Location"]
    failed_publication = _fail_terminal_once(monkeypatch, run_id)
    try:
        initial = _get_live(client, location)
        assert initial["buses"][0]["connection"] == "waiting"
        assert initial["buses"][0]["last_point"] is None
        with _live_subscription(client, run_id) as socket:
            release_start.set()
            online = _wait_for_connection(client, location, "online")
            assert online["summary"]["buses_on_line"] == 1
            if socket is not None:
                _check_open_publications(socket, run_id, online)

            advance_clock.set()
            lost = _wait_for_connection(client, location, "lost")
            if socket is not None:
                # Verify the clock event and leave the client's revision behind.
                clock = next(_publications(socket, run_id))
                assert clock["type"] == "run_updated"
                assert clock["payload"]["revision"] == lost["revision"]
                assert datetime.fromisoformat(
                    clock["payload"]["simulation_at"]
                ) == datetime.fromisoformat(lost["summary"]["simulation_at"])
        _check_public_summary(client, lost)
        event_id, gap_id = _check_lost_snapshot(online, lost)

        with _live_subscription(client, run_id) as socket:
            release_return.set()
            _wait_for_run(client, location, "completed")
            recovered = _get_live(client, location)
            assert recovered["revision"] > lost["revision"]
            assert recovered["open_episodes"] == []
            assert recovered["summary"]["open_deviations"] == 0
            (closed,) = [
                item
                for item in recovered["summary"]["recent_events"]
                if item["kind"] == "deviation"
            ]
            assert closed["event_id"] == event_id
            assert closed["ended_at"] is not None
            (gap,) = [
                item
                for item in recovered["summary"]["recent_events"]
                if item["event_id"] == gap_id
            ]
            assert gap["ended_at"] == recovered["buses"][0]["last_point"]["observed_at"]
            assert recovered["summary"]["passed"] + recovered["summary"]["failed"] == 1
            if socket is not None:
                _check_closed_publications(
                    socket, run_id, closed, online["revision"], recovered["revision"]
                )
                assert failed_publication.is_set()
    finally:
        release_start.set()
        release_return.set()


def test_simulation_records_reference_events_with_their_actual_bounds(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    motion = simulation_settings["motion"]
    assert isinstance(motion, dict)
    motion["speed_variation_mps"] = 12
    simulation_settings["scenario"] = [
        {
            "scenario_id": "bypass",
            "bus_id": "b1",
            "kind": "detour",
            "exit_node_id": 101002,
            "rejoin_node_id": 101004,
        },
        {
            "scenario_id": "short-traffic",
            "bus_id": "b1",
            "kind": "traffic",
            "offset_s": 0.2,
            "duration_s": 0.2,
            "speed_factor": 0.5,
        },
        {
            "scenario_id": "slow-traffic",
            "bus_id": "b1",
            "kind": "traffic",
            "offset_s": 20,
            "duration_s": 30,
            "speed_factor": 0.1,
        },
        {
            "scenario_id": "early-departure",
            "bus_id": "b1",
            "kind": "early",
            "visit_id": "v7-start",
            "advance_s": 30,
        },
        {
            "scenario_id": "outlier",
            "bus_id": "b2",
            "kind": "gps_outlier",
            "offset_s": 250,
            "offset_m": 300,
        },
    ]
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    assignment, other_assignment = created.json()["assignments"]
    run_trip_id = assignment["run_trip_id"]
    location = created.headers["Location"]
    client = simulation_client.http
    _wait_for_run(client, location, "completed")
    trip_url = f"{location}/trips/{run_trip_id}"
    data = client.get(f"{trip_url}/report").json()
    assert datetime.fromisoformat(data["actual_start"]) == (
        datetime.fromisoformat(data["planned_start"]) - timedelta(seconds=30)
    )
    assert data["reference_verdict"] == "fail"
    assert data["decision"]["verdict"] == "fail"
    assert data["episodes"]
    other_trip_id = other_assignment["run_trip_id"]
    other_report = client.get(f"{location}/trips/{other_trip_id}/report")
    assert other_report.status_code == 200
    assert other_report.json()["reference_verdict"] == "pass"
    assert other_report.json()["decision"]["verdict"] == "pass"
    assert not other_report.json()["episodes"]
    series = client.get(f"{trip_url}/series")
    assert series.status_code == 200
    assert series.json()["episodes"] == data["episodes"]
    assert series.json()["visits"] == data["stops"]["visits"]

    async def read_reference(trip_id: str) -> tuple[ReferenceSample, ...]:
        engine = make_engine(DatabaseSettings())
        try:
            async with open_session(make_session_factory(engine)) as session:
                return await SimulationRepository(session).read_reference(trip_id)
        finally:
            await engine.dispose()

    samples = asyncio.run(read_reference(run_trip_id))
    assert any(
        event.kind == "gps_outlier"
        for sample in asyncio.run(read_reference(other_trip_id))
        for event in sample.events
    )
    events = {
        event.kind: event
        for sample in samples
        for event in sample.events
        if event.scenario_id != "slow-traffic"
    }
    assert events["detour"].scenario_id == "bypass"
    assert events["detour"].ended_at is not None
    assert events["detour"].started_at < events["detour"].ended_at
    assert events["missed_stop"].visit_id == "v7-square"
    assert events["early"].started_at == samples[0].observation.observed_at
    traffic = events["traffic"]
    assert traffic.ended_at is not None
    assert traffic.ended_at - traffic.started_at == timedelta(seconds=0.2)
    start = samples[0].observation.observed_at
    speeds_in_traffic = [
        sample.observation.speed_mps
        for sample in samples
        if 29 <= (sample.observation.observed_at - start).total_seconds() < 50
    ]
    assert speeds_in_traffic
    assert 0 < max(speeds_in_traffic) <= 1.21


def test_simulation_rejects_departure_outside_datetime_range(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    simulation_settings["scenario"] = [
        {
            "scenario_id": "early-departure",
            "bus_id": "b1",
            "kind": "early",
            "visit_id": "v7-start",
            "advance_s": 10**12,
        },
    ]
    response = simulation_client.start(simulation_settings)
    assert response.status_code == 422
    assert response.json() == {"code": "invalid_scenario"}


def test_simulation_records_actual_arrival_and_separate_outliers(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    motion = simulation_settings["motion"]
    assert isinstance(motion, dict)
    motion["speed_variation_mps"] = 30
    simulation_settings["scenario"] = [
        {
            "scenario_id": "late-stop",
            "bus_id": "b1",
            "kind": "late",
            "visit_id": "v7-stroitel",
            "delay_s": 90,
        },
        *(
            {
                "scenario_id": scenario_id,
                "bus_id": "b1",
                "kind": "gps_outlier",
                "offset_s": 5,
                "offset_m": 300,
            }
            for scenario_id in ("outlier-one", "outlier-two")
        ),
    ]
    client = simulation_client.http
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    _wait_for_run(client, location, "completed")
    events = client.get(f"{location}/datasets/reference-events").json()
    points = client.get(f"{location}/datasets/gps").json()
    outlier_times = [
        event["started_at"] for event in events if event["kind"] == "gps_outlier"
    ]
    assert len(set(outlier_times)) == len(outlier_times) == 2
    (arrival,) = (event for event in events if event["kind"] == "late")
    at = datetime.fromisoformat(arrival["started_at"])
    at_stop = [
        datetime.fromisoformat(point["observed_at"])
        for point in points
        if point["coordinates"] == arrival["coordinates"]
    ]
    assert at_stop
    assert at <= at_stop[0] < at + timedelta(seconds=5)


type GpsConflict = Literal["none", "before_complete", "after_complete"]


def _out_of_order_ticks(
    run: SimulationRun, release_missing_point: Event, conflict: GpsConflict
) -> Iterator[SimulationTick]:
    (trip,) = run.trips
    assignment = trip.assignment
    trip_id = assignment.run_trip_id
    first, second, *_ = assignment.plan.visits
    start, end = first.planned_at, second.planned_at
    one = Observation(start, first.coordinates, 2, None)
    two = Observation(end, second.coordinates, 2, None)
    first_gps = GpsPoint(trip_id, assignment.bus_id, 1, one)
    second_gps = GpsPoint(trip_id, assignment.bus_id, 2, two)
    yield SimulationTick(
        start,
        (
            TripStarted(trip_id, start),
            second_gps,
            second_gps,
            ReferenceSample(trip_id, one, (), (first.visit_id,)),
        ),
    )
    yield SimulationTick(
        end,
        (
            TripFinished(trip_id, end, 2),
            ReferenceSample(trip_id, two, (), (second.visit_id,)),
        ),
    )
    while not release_missing_point.is_set():
        yield SimulationTick(end, ())
    if conflict != "before_complete":
        yield SimulationTick(end, (first_gps, first_gps))
    if conflict == "after_complete":
        for _ in range(24):
            yield SimulationTick(end, ())
    if conflict != "none":
        yield SimulationTick(end, (GpsPoint(trip_id, assignment.bus_id, 2, one),))


@pytest.mark.parametrize("conflict", ["none", "before_complete", "after_complete"])
def test_simulation_records_retries_and_waits_for_missing_sequence(
    simulation_client: SimulationClient,
    simulation_settings: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    conflict: GpsConflict,
) -> None:
    release_missing_point = Event()

    def out_of_order_ticks(
        _simulator: Simulator, run: SimulationRun
    ) -> Iterator[SimulationTick]:
        return _out_of_order_ticks(run, release_missing_point, conflict)

    monkeypatch.setattr(Simulator, "ticks", out_of_order_ticks)
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    client = simulation_client.http
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201
    location = created.headers["Location"]
    (trip,) = created.json()["assignments"]
    report_url = f"{location}/trips/{trip['run_trip_id']}/report"
    try:
        deadline = monotonic() + 5
        report = client.get(report_url).json()
        while report["actual_end"] is None:
            assert monotonic() < deadline
            sleep(0.01)
            report = client.get(report_url).json()
        assert report["decision"] is None
        assert report["stops"]["confirmed_count"] == 0
        assert report["observed_from"] == report["observed_to"]
    finally:
        release_missing_point.set()

    _wait_for_run(client, location, "completed" if conflict == "none" else "failed")
    report = client.get(report_url).json()
    assert report["actual_start"] < report["actual_end"]
    if conflict != "none":
        stop = client.patch(location, json={"state": "stopped"})
        assert stop.status_code == 409
        assert stop.json() == {"code": "run_state_conflict"}
    if conflict == "before_complete":
        assert report["decision"] is None
        assert report["observed_from"] == report["observed_to"]
    else:
        assert report["stops"]["confirmed_count"] == 2
        assert report["observed_from"] == report["actual_start"]
        assert report["observed_to"] == report["actual_end"]


def test_concurrent_simulation_creates_one_run(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    key = token_hex(16)
    with ThreadPoolExecutor(max_workers=18) as pool:
        responses = list(
            pool.map(
                lambda _: simulation_client.start(simulation_settings, key), range(18)
            )
        )
    first = responses[0]
    assert first.status_code == 201
    for response in responses:
        assert response.status_code == 201
        assert response.headers["Location"] == first.headers["Location"]
        assert response.json() == first.json()


def test_simulation_resumes_committed_recording_after_shutdown(
    monkeypatch: pytest.MonkeyPatch,
    simulation_client: SimulationClient,
    simulation_settings: dict[str, object],
) -> None:
    finish = Event()

    def interrupted_ticks(
        _simulator: Simulator, run: SimulationRun
    ) -> Iterator[SimulationTick]:
        (trip,) = run.trips
        assignment = trip.assignment
        first = assignment.plan.visits[0]
        at = first.planned_at
        point = Observation(at, first.coordinates, 0, None)
        yield SimulationTick(
            at,
            (
                TripStarted(assignment.run_trip_id, at),
                GpsPoint(assignment.run_trip_id, assignment.bus_id, 1, point),
                ReferenceSample(assignment.run_trip_id, point, (), (first.visit_id,)),
            ),
        )
        while not finish.is_set():
            yield SimulationTick(at, ())
        yield SimulationTick(at, (TripFinished(assignment.run_trip_id, at, 1),))

    monkeypatch.setattr(Simulator, "ticks", interrupted_ticks)
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    original_app = setup_server().config.app
    assert isinstance(original_app, FastAPI)
    with TestClient(original_app, headers=_session_headers()) as client:
        created = client.post("/api/runs", json=simulation_settings)
        assert created.status_code == 201
        run = created.json()
        simulation_client.run_ids.add(run["run_id"])
        (trip,) = run["assignments"]
        location = created.headers["Location"]
        report_url = f"{location}/trips/{trip['run_trip_id']}/report"
        deadline = monotonic() + 5
        report = client.get(report_url).json()
        while report["observed_from"] is None:
            assert monotonic() < deadline
            sleep(0.01)
            report = client.get(report_url).json()
        assert report["stops"]["confirmed_count"] == 1
        assert [visit["status"] for visit in report["stops"]["visits"]] == [
            "confirmed",
            *(["pending"] * 4),
        ]
        assert report["decision"] is None

    finish.set()
    new_app = setup_server(resume_simulations=True).config.app
    assert isinstance(new_app, FastAPI)
    with TestClient(new_app, headers=_session_headers()) as client:
        _wait_for_run(client, location, "completed")
        resumed = client.get(report_url).json()
        assert resumed["observed_from"] == report["observed_from"]
        assert resumed["stops"]["confirmed_count"] == report["stops"]["confirmed_count"]
        assert (
            resumed["stops"]["confirmed_fraction"]
            == report["stops"]["confirmed_fraction"]
        )
        assert resumed["stops"]["visits"][0] == report["stops"]["visits"][0]
        assert {visit["status"] for visit in resumed["stops"]["visits"][1:]} == {
            "unconfirmed"
        }
        assert resumed["decision"]["verdict"] == "fail"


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
    with TestClient(app, headers=_session_headers()) as client:
        yield client


@pytest.fixture
def seeded_catalog_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "CENTRIFUGO_TOKEN_SECRET",
        getenv("COFFEE_TEST_CENTRIFUGO_TOKEN_SECRET", TEST_SECRET),
    )
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("CENTRIFUGO_API_KEY", getenv("CENTRIFUGO_API_KEY", "test"))
    asyncio.run(_clear_catalog())
    assert asyncio.run(
        apply_seed(Seed("Каталог v1 для сценариев тестов", _legacy_seed))
    )
    app = setup_server().config.app
    assert isinstance(app, FastAPI)
    with TestClient(app, headers=_session_headers()) as client:
        yield client
    asyncio.run(_clear_catalog())


async def _legacy_seed(session: AsyncSession) -> bool:
    return await insert_catalog(session, build_urban_catalog())


def test_import_route_file(seeded_catalog_client: TestClient) -> None:
    client = seeded_catalog_client
    example = Path(__file__).parents[1] / "frontend/public/route-example.json"
    payload = json.loads(example.read_text())
    direction = payload["directions"]["d901-outbound"]
    direction["stops"].append(999)
    response = client.post("/api/routes/import", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "unknown_stop"
    direction["stops"].pop()

    response = client.post("/api/routes/import", json=payload)
    assert response.status_code == 201
    assert response.json() == ["r901"]
    plan = client.get("/api/directions/d901-outbound").json()
    assert plan["geometry"]["coordinates"] == list(payload["nodes"].values())
    trip_id = plan["trips"][0]["trip_id"]
    assert len(client.get(f"/api/trips/{trip_id}/plan").json()["schedule"]) == 2
    assert client.post("/api/routes/import", json=payload).status_code == 409
    assert [r["route_id"] for r in client.get("/api/routes").json()] == [
        "r7",
        "r30",
        "r901",
    ]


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
        "headway_minutes": 12,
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
        "headway_minutes": 22,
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


def test_default_detour_finds_exit_when_internal_bypass_edge_is_first(
    seeded_catalog_client: TestClient,
) -> None:
    async def reorder_edges() -> None:
        engine = make_engine(DatabaseSettings())
        try:
            async with open_session(make_session_factory(engine)) as session:
                await session.execute(
                    update(RoadEdge)
                    .where(RoadEdge.edge_id == "e7-detour-2")
                    .values(id=0)
                )
        finally:
            await engine.dispose()

    asyncio.run(reorder_edges())
    path = seeded_catalog_client.get("/api/directions/d7-loop/detour")
    assert path.status_code == 200, path.text
    assert path.json()["detour_edge_ids"] == ["e7-detour-1", "e7-detour-2"]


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


def test_concurrent_trip_plan_seeds_apply_once(
    empty_catalog_client: TestClient,
) -> None:
    async def seed_twice() -> tuple[bool, bool]:
        seed = SEEDS["trip-plans"]
        first, second = await asyncio.gather(apply_seed(seed), apply_seed(seed))
        return first, second

    assert sorted(asyncio.run(seed_twice())) == [False, True]

    routes_resp = empty_catalog_client.get("/api/routes")
    assert routes_resp.status_code == 200
    assert {r["route_id"] for r in routes_resp.json()} == {
        "r1",
        "r7",
        "r8",
        "r30",
        "r36",
        "r55",
        "r62",
        "r85",
    }
    asyncio.run(_clear_catalog())


def test_seed_preserves_partial_catalog(empty_catalog_client: TestClient) -> None:
    async def seed_with_existing_stop() -> None:
        engine = make_engine(DatabaseSettings())
        factory = make_session_factory(engine)
        try:
            async with open_session(factory) as session:
                session.add(
                    Stop(stop_id="existing", name="Existing", longitude=0, latitude=0)
                )
            assert not await apply_seed(SEEDS["trip-plans"])
            async with open_session(factory) as session:
                assert await session.scalar(select(Stop.stop_id)) == "existing"
        finally:
            await engine.dispose()

    try:
        asyncio.run(seed_with_existing_stop())
        assert empty_catalog_client.get("/api/routes").json() == []
    finally:
        asyncio.run(_clear_catalog())


@pytest.mark.parametrize(
    ("direction_id", "trip_id", "closed"),
    [
        ("d7-loop", "t101", True),
        ("d30-outbound", "t301", False),
        ("d30-inbound", "t302", False),
        *(
            (f"d{n}-outbound", f"d{n}-outbound-0800", False)
            for n in (1, 8, 36, 55, 62, 85)
        ),
    ],
)
def test_osm_catalog_keeps_stops_on_the_road_in_visit_order(
    empty_catalog_client: TestClient, direction_id: str, trip_id: str, *, closed: bool
) -> None:
    client = empty_catalog_client
    try:
        assert asyncio.run(apply_seed(SEEDS["trip-plans"]))
        response = client.get(f"/api/trips/{trip_id}/resolved-plan")
        assert response.status_code == 200, response.text
        plan = response.json()
        points = plan["geometry"]["coordinates"]
        visits = plan["visits"]
        assert plan["plan_version"] == "osm-tyumen-v3"
        assert points[0] == visits[0]["coordinates"]
        assert points[-1] == visits[-1]["coordinates"]
        assert (points[0] == points[-1]) is closed
        position = -1
        for visit in visits:
            assert visit["stop_id"].startswith("osm-")
            position = points.index(visit["coordinates"], position + 1)

        direction = f"/api/directions/{direction_id}"
        network = client.get(f"{direction}/road-network").json()
        road_points: list[list[float]] = []
        for edge in network["edges"]:
            if edge["on_plan"]:
                for point in edge["geometry"]["coordinates"]:
                    if not road_points or road_points[-1] != point:
                        road_points.append(point)
        assert points == road_points
        assert len(points) > len(visits) >= 12
        assert (
            sum(
                hypot((x2 - x1) * 60_500, (y2 - y1) * 111_200)
                for (x1, y1), (x2, y2) in pairwise(points)
            )
            > 9000
        )
        assert all(a["planned_at"] < b["planned_at"] for a, b in pairwise(visits))
        detour = client.get(f"{direction}/detour")
        assert detour.status_code == 200, detour.text
    finally:
        asyncio.run(_clear_catalog())


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_existing_osm_catalog_upgrades_to_city_routes(
    empty_catalog_client: TestClient,
    version: str,
) -> None:
    async def original_osm(session: AsyncSession) -> bool:
        return await insert_catalog(
            session,
            _build_osm_catalog(
                f"tyumen_routes_{version}.json", f"osm-tyumen-{version}"
            ),
        )

    client = empty_catalog_client
    try:
        assert asyncio.run(apply_seed(Seed("Старый каталог", original_osm)))
        assert asyncio.run(apply_seed(SEEDS["trip-plans"]))
        assert not asyncio.run(apply_seed(SEEDS["trip-plans"]))
        routes = client.get("/api/routes").json()
        assert len(routes) == 8
        for route in routes:
            for direction in route["directions"]:
                plan = client.get(f"/api/directions/{direction['direction_id']}").json()
                assert plan["plan_version"] == "osm-tyumen-v3"
                assert len(plan["visits"]) >= 12
    finally:
        asyncio.run(_clear_catalog())


def test_osm_seed_upgrades_only_original_demo_and_keeps_run_snapshot(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    simulation_settings["assignments"] = [
        {"bus_id": "b1", "trip_id": "t101", "plan_version": "v1"}
    ]
    simulation_settings["scenario"] = []
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201, created.text
    location = created.headers["Location"]
    (assignment,) = created.json()["assignments"]
    saved_plan_url = f"{location}/trips/{assignment['run_trip_id']}/plan"
    snapshot = client.get(saved_plan_url).json()
    assert client.patch(location, json={"state": "stopped"}).status_code == 200

    async def customize_direction() -> None:
        engine = make_engine(DatabaseSettings())
        try:
            async with open_session(make_session_factory(engine)) as session:
                await session.execute(
                    update(Direction)
                    .where(Direction.direction_id == "d30-inbound")
                    .values(from_stop_name="Своя остановка")
                )
        finally:
            await engine.dispose()

    asyncio.run(customize_direction())
    assert asyncio.run(apply_seed(SEEDS["trip-plans"]))
    assert not asyncio.run(apply_seed(SEEDS["trip-plans"]))
    current = client.get("/api/trips/t101/resolved-plan").json()
    assert current["geometry"] != snapshot["geometry"]
    assert current["plan_version"] == "osm-tyumen-v3"
    assert current["departure_at"] == snapshot["departure_at"]
    assert len(current["visits"]) > len(snapshot["visits"])
    assert client.get(saved_plan_url).json() == snapshot
    untouched = client.get("/api/directions/d30-inbound").json()
    assert untouched["plan_version"] == "v1"
    directions = [
        direction
        for route in client.get("/api/routes").json()
        for direction in route["directions"]
    ]
    inbound = next(d for d in directions if d["direction_id"] == "d30-inbound")
    assert inbound["from_stop_name"] == "Своя остановка"
    assert client.get("/api/trips/d62-outbound-0800/resolved-plan").status_code == 200


IMPORT_RULES: dict[str, int | float | bool] = {
    "route_tolerance_m": 50,
    "stop_radius_m": 25,
    "max_gps_gap_s": 30,
    "early_tolerance_s": 60,
    "late_tolerance_s": 120,
    "min_confirmed_fraction": 1,
    "fail_on_deviation": True,
    "fail_on_schedule_violation": True,
    "match_tolerance_s": 15,
}


@dataclass
class ImportClient:
    http: TestClient
    run_ids: set[str] = field(default_factory=set)
    rules: dict[str, int | float | bool] = field(default_factory=IMPORT_RULES.copy)

    def post_track(
        self,
        track: str | bytes,
        *,
        plan: tuple[str, str] = ("t101", "v1"),
        bus_id: str = "b1",
        rules_filename: str | None = None,
        key: str | None = None,
    ) -> Response:
        response = self.http.post(
            "/api/runs",
            headers={"Idempotency-Key": key} if key is not None else None,
            files={
                "bus_id": (None, bus_id),
                "trip_id": (None, plan[0]),
                "plan_version": (None, plan[1]),
                "rules": (rules_filename, json.dumps(self.rules), "application/json"),
                "file": ("track.json", track, "application/json"),
            },
        )
        if response.status_code == 201:
            self.run_ids.add(response.json()["run_id"])
        return response


async def _clear_imported_runs(run_ids: set[str]) -> None:
    engine = make_engine(DatabaseSettings())
    try:
        async with open_session(make_session_factory(engine)) as session:
            await session.execute(
                delete(ImportedRunRow).where(ImportedRunRow.run_id.in_(run_ids))
            )
    finally:
        await engine.dispose()


@pytest.fixture
def import_client(seeded_catalog_client: TestClient) -> Iterator[ImportClient]:
    client = ImportClient(seeded_catalog_client)
    yield client
    if client.run_ids:
        asyncio.run(_clear_imported_runs(client.run_ids))


def _observation(at: str, coordinates: list[float]) -> dict[str, object]:
    return {
        "observed_at": at,
        "coordinates": coordinates,
        "speed_mps": 0,
        "heading_deg": None,
    }


@pytest.fixture
def catalog_plan(import_client: ImportClient) -> Response:
    response = import_client.http.get("/api/trips/t101/resolved-plan")
    assert response.status_code == 200
    return response


@pytest.fixture
def scheduled_track(catalog_plan: Response) -> str:
    return json.dumps(
        [
            _observation(visit["planned_at"], visit["coordinates"])
            for visit in catalog_plan.json()["visits"]
        ]
    )


def test_import_track_returns_saved_report_and_plan(
    import_client: ImportClient, catalog_plan: Response, scheduled_track: str
) -> None:
    client = import_client.http
    plan = catalog_plan.json()
    response = import_client.post_track(scheduled_track)

    assert response.status_code == 201
    created = response.json()
    (assignment,) = created["assignments"]
    location = response.headers["Location"]
    assert location == f"/api/runs/{created['run_id']}"
    assert created["state"] == assignment["state"] == "completed"
    run = client.get(location)
    assert run.status_code == 200
    assert run.json()["source"] == "import"

    # The report and snapshot survive removal of the original catalog entries.
    asyncio.run(_clear_catalog())
    assert client.get("/api/trips/t101/resolved-plan").status_code == 404
    trip_location = f"{location}/trips/{assignment['run_trip_id']}"
    saved_plan = client.get(f"{trip_location}/plan")
    assert saved_plan.status_code == 200
    assert saved_plan.json() == plan
    report_response = client.get(f"{trip_location}/report")
    assert report_response.status_code == 200
    report = report_response.json()
    assert report["bus_id"] == "b1"
    assert report["trip_id"] == "t101"
    assert report["rules"] == IMPORT_RULES
    assert datetime.fromisoformat(report["actual_start"]) == datetime.fromisoformat(
        plan["visits"][0]["planned_at"]
    )
    assert datetime.fromisoformat(report["actual_end"]) == datetime.fromisoformat(
        plan["visits"][-1]["planned_at"]
    )
    assert report["actual_start"] == report["observed_from"]
    assert report["actual_end"] == report["observed_to"]
    assert report["planned_start"] == plan["visits"][0]["planned_at"]
    assert report["planned_end"] == plan["visits"][-1]["planned_at"]
    assert [visit["status"] for visit in report["stops"]["visits"]] == ["confirmed"] * 5
    assert report["stops"]["confirmed_fraction"] == 1
    assert report["episodes"] == []
    assert report["decision"] == {"verdict": "pass", "reasons": []}
    assert report["reference_verdict"] is None
    wrong_assignment = client.get(f"{location}/trips/missing/report")
    assert wrong_assignment.status_code == 404
    assert wrong_assignment.json() == {"code": "run_trip_not_found"}


@pytest.fixture
def invalid_tracks() -> tuple[str | bytes, ...]:
    point = _observation("2026-11-28T18:50:00Z", [65.53, 57.15])
    return (
        b"",
        b"\xff",
        "[",
        "[]",
        json.dumps([point | {"coordinates": [65.53, 91]}]),
        json.dumps([point | {"speed_mps": float("inf")}]),
        json.dumps([point | {"bus_id": "unrelated-bus"}]),
        json.dumps([point | {"observed_at": "2026-11-28T18:50:00"}]),
        json.dumps([point | {"observed_at": "2026-11-28T18:50:00.0000001Z"}]),
        json.dumps([point, point | {"observed_at": "2026-11-28T18:49:59Z"}]),
    )


def test_import_errors_leave_idempotency_key_available(
    import_client: ImportClient,
    invalid_tracks: tuple[str | bytes, ...],
    scheduled_track: str,
) -> None:
    key = token_hex(16)
    for track in invalid_tracks:
        response = import_client.post_track(track, key=key)
        assert response.status_code == 422
        assert response.json() == {"code": "invalid_track"}
        assert "Location" not in response.headers

    missing = import_client.post_track(scheduled_track, plan=("missing", "v1"), key=key)
    assert missing.status_code == 404
    assert missing.json() == {"code": "trip_not_found"}
    outdated = import_client.post_track(
        scheduled_track, plan=("t101", "outdated"), key=key
    )
    assert outdated.status_code == 409
    assert outdated.json() == {"code": "plan_version_mismatch"}
    assert import_client.post_track(scheduled_track, key=key).status_code == 201


def test_import_rejects_non_finite_rules_for_both_multipart_encodings(
    import_client: ImportClient, scheduled_track: str
) -> None:
    import_client.rules["route_tolerance_m"] = float("inf")
    for filename in (None, "rules.json"):
        response = import_client.post_track(scheduled_track, rules_filename=filename)
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == [
            "body",
            "rules",
            "route_tolerance_m",
        ]


@pytest.fixture
def replay_tracks() -> tuple[str, str, str]:
    point = _observation("2026-11-28T18:50:00Z", [65.53, 57.15])
    track = json.dumps([point])
    equivalent = json.dumps(
        [point | {"observed_at": "2026-11-28T23:50:00+05:00", "speed_mps": 0.0}],
        indent=2,
        sort_keys=True,
    )
    return track, equivalent, json.dumps([point | {"speed_mps": 1}])


def test_equivalent_concurrent_imports_reuse_run_after_catalog_change(
    import_client: ImportClient, replay_tracks: tuple[str, str, str]
) -> None:
    key = token_hex(16)
    track, equivalent, different = replay_tracks
    with ThreadPoolExecutor(max_workers=2) as pool:
        original_future = pool.submit(import_client.post_track, track, key=key)
        repeat_future = pool.submit(
            import_client.post_track, equivalent, key=key, rules_filename="rules.json"
        )
        original, repeat = original_future.result(), repeat_future.result()
    assert original.status_code == repeat.status_code == 201
    assert repeat.headers["Location"] == original.headers["Location"]
    assert repeat.json() == original.json()

    asyncio.run(_clear_catalog())
    replay = import_client.post_track(equivalent, key=key)
    assert replay.status_code == 201
    assert replay.headers["Location"] == original.headers["Location"]
    assert replay.json() == original.json()
    conflict = import_client.post_track(different, key=key)
    assert conflict.status_code == 409
    assert conflict.json() == {"code": "idempotency_conflict"}


@pytest.fixture
def diverted_track(catalog_plan: Response) -> str:
    start_visit, missed_visit, _, late_visit, finish_visit = catalog_plan.json()[
        "visits"
    ]
    start = datetime.fromisoformat(start_visit["planned_at"])
    on_route = start_visit["coordinates"]
    off_route = [66, 58]
    points = [
        _observation((start + timedelta(seconds=seconds)).isoformat(), coordinates)
        for seconds, coordinates in enumerate(
            [
                on_route,
                off_route,
                off_route,
                on_route,
                off_route,
                off_route,
                on_route,
                off_route,
                on_route,
            ]
        )
    ]
    missed_at = datetime.fromisoformat(missed_visit["planned_at"])
    points.extend(
        _observation((missed_at + timedelta(seconds=seconds)).isoformat(), on_route)
        for seconds in range(-15, 61, 15)
    )
    late_at = datetime.fromisoformat(late_visit["planned_at"]) + timedelta(minutes=3)
    points.extend(
        [
            _observation(late_at.isoformat(), late_visit["coordinates"]),
            _observation(finish_visit["planned_at"], finish_visit["coordinates"]),
        ]
    )

    return json.dumps(points)


def test_analytics_links_each_execution_to_its_report_comparison_and_charts(
    import_client: ImportClient, scheduled_track: str, diverted_track: str
) -> None:
    client = import_client.http
    bus_id = f"analytics-{token_hex(8)}"
    filters = {"route_id": "r7", "bus_id": bus_id}
    for count, track in enumerate((scheduled_track, diverted_track), start=1):
        assert import_client.post_track(track, bus_id=bus_id).status_code == 201
        totals = client.get("/api/analytics", params=filters).json()["totals"]
        assert (totals["runs"], totals["trips"], totals["interrupted"]) == (
            count,
            count,
            0,
        )
    analytics = client.get("/api/analytics", params=filters)
    assert analytics.status_code == 200
    trips = analytics.json()["trips"]
    assert {trip["run_id"] for trip in trips} == import_client.run_ids
    assert [trip["trip_id"] for trip in trips] == ["t101", "t101"]
    assert {trip["verdict"] for trip in trips} == {"pass", "fail"}
    for trip in trips:
        run_id, run_trip_id = trip["run_id"], trip["run_trip_id"]
        filtered = client.get("/api/analytics", params={**filters, "run_id": run_id})
        assert filtered.json()["trips"] == [trip]
        totals = filtered.json()["totals"]
        assert totals["completed"] == 1
        assert totals["passed"] == int(trip["verdict"] == "pass")
        assert totals["failed"] == int(trip["verdict"] == "fail")
        assert totals["deviations"] == trip["deviations"]
        trip_url = f"/api/runs/{run_id}/trips/{run_trip_id}"
        report = client.get(f"{trip_url}/report")
        comparison = client.get(f"{trip_url}/comparison")
        series = client.get(f"{trip_url}/series")
        assert report.status_code == comparison.status_code == series.status_code == 200
        decision = report.json()["decision"]
        assert decision["verdict"] == trip["verdict"]
        assert comparison.json()["observed"] == decision
        assert comparison.json()["available"] is False
        chart = series.json()
        assert chart["route_tolerance_m"] == report.json()["rules"]["route_tolerance_m"]
        assert chart["visits"] == report.json()["stops"]["visits"]
        assert len(chart["episodes"]) == trip["deviations"]
        assert chart["distances"]


def test_import_explains_deviations_schedule_violation_and_stop_coverage(
    import_client: ImportClient, diverted_track: str
) -> None:
    client = import_client.http
    response = import_client.post_track(diverted_track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    location = response.headers["Location"]
    trip_url = f"{location}/trips/{assignment['run_trip_id']}"
    report = client.get(f"{trip_url}/report")
    assert report.status_code == 200
    result = report.json()
    episodes = result["episodes"]
    assert len(episodes) == 2
    assert [episode["duration_s"] for episode in episodes] == [2, 2]
    assert [episode["end_reason"] for episode in episodes] == ["returned", "returned"]
    assert all(episode["from_visit_id"] == "v7-start" for episode in episodes)
    assert all(episode["to_visit_id"] == "v7-stroitel" for episode in episodes)
    # Report links open the same bus at two distinct positions in its recording.
    history = client.get(
        f"{location}/history",
        params={"from": result["observed_from"], "to": result["observed_to"]},
    )
    assert history.status_code == 200
    (track,) = history.json()["trips"]
    assert track["run_trip_id"] == assignment["run_trip_id"]
    first_point = datetime.fromisoformat(track["points"][0]["observed_at"])
    assert first_point == datetime.fromisoformat(result["observed_from"])
    assert first_point < datetime.fromisoformat(episodes[0]["started_at"])
    assert [(e["event_id"], e["started_at"]) for e in track["episodes"]] == [
        (e["event_id"], e["started_at"]) for e in episodes
    ]
    stops = result["stops"]
    assert (stops["confirmed_count"], stops["planned_count"]) == (3, 5)
    assert stops["confirmed_fraction"] == 0.6
    for visit in stops["visits"][1:3]:
        assert (
            visit["observed_at"] is visit["delta_s"] is visit["schedule_status"] is None
        )
    assert [v["status"] for v in stops["visits"]] == [
        "confirmed",
        "missed",
        "unconfirmed",
        "confirmed",
        "confirmed",
    ]
    assert result["stops"]["visits"][3]["schedule_status"] == "late"
    assert result["stops"]["visits"][3]["delta_s"] == 180
    assert result["decision"]["verdict"] == "fail"
    reasons = {reason["rule"]: reason for reason in result["decision"]["reasons"]}
    assert reasons["min_confirmed_fraction"]["actual"] == 0.6
    assert reasons["min_confirmed_fraction"]["visit_ids"] == [
        "v7-stroitel",
        "v7-square",
    ]
    assert reasons["fail_on_deviation"]["event_ids"] == [
        e["event_id"] for e in episodes
    ]
    assert reasons["fail_on_schedule_violation"]["visit_ids"] == ["v7-university"]

    series = client.get(f"{trip_url}/series")
    assert series.status_code == 200
    chart = series.json()
    assert chart["run_id"] == assignment["run_id"]
    assert chart["run_trip_id"] == assignment["run_trip_id"]
    assert chart["route_tolerance_m"] == IMPORT_RULES["route_tolerance_m"]
    assert chart["episodes"] == episodes
    assert chart["visits"] == result["stops"]["visits"]
    assert {sample["quality"] for sample in chart["distances"]} == {
        "observed",
        "estimated",
        "unconfirmed",
    }
    assert all(
        sample["coordinates"] is sample["distance_m"] is None
        for sample in chart["distances"]
        if sample["quality"] == "unconfirmed"
    )
    for visit in chart["visits"][1:3]:
        passages = client.get(f"{location}/stops/{visit['stop_id']}/visits")
        assert passages.status_code == 200
        assert [passage["visit"] for passage in passages.json()] == [visit]


@pytest.fixture
def equal_time_track(catalog_plan: Response) -> str:
    first, second, *_ = catalog_plan.json()["visits"]
    at = datetime.fromisoformat(first["planned_at"]).astimezone(UTC).isoformat()
    return json.dumps(
        [_observation(at, visit["coordinates"]) for visit in (first, second)]
    )


def test_import_preserves_file_order_for_equal_observation_times(
    import_client: ImportClient, equal_time_track: str
) -> None:
    client = import_client.http
    response = import_client.post_track(equal_time_track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    result = client.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert result.status_code == 200
    report = result.json()
    assert report["actual_start"] == report["actual_end"]
    assert [visit["status"] for visit in report["stops"]["visits"][:2]] == [
        "confirmed",
        "confirmed",
    ]


@pytest.fixture
def overlapping_stop_track(catalog_plan: Response) -> str:
    first, second, *_ = catalog_plan.json()["visits"]
    return json.dumps(
        [
            _observation(first["planned_at"], second["coordinates"]),
            _observation(second["planned_at"], second["coordinates"]),
        ]
    )


def test_import_matches_overlapping_stops_in_plan_order(
    import_client: ImportClient, overlapping_stop_track: str
) -> None:
    import_client.rules["stop_radius_m"] = 1_000
    response = import_client.post_track(overlapping_stop_track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    report = import_client.http.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    visits = report.json()["stops"]["visits"]
    assert [visit["schedule_status"] for visit in visits[:2]] == ["on_time", "on_time"]


@pytest.fixture
def early_return_track(catalog_plan: Response) -> str:
    first, *_ = catalog_plan.json()["visits"]
    return json.dumps(
        [
            _observation(first["planned_at"], first["coordinates"]),
            _observation("2026-11-28T23:52:52.800+05:00", [65.538210, 57.150890]),
            _observation("2026-11-29T00:02:00+05:00", first["coordinates"]),
        ]
    )


def test_import_confirms_early_return_and_leaves_gaps_unconfirmed(
    import_client: ImportClient, early_return_track: str
) -> None:
    response = import_client.post_track(early_return_track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    report = import_client.http.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    visits = report.json()["stops"]["visits"]
    assert visits[0]["schedule_status"] == "on_time"
    assert [visit["status"] for visit in visits[1:-1]] == ["unconfirmed"] * 3
    assert visits[-1]["status"] == "confirmed"
    assert visits[-1]["schedule_status"] == "early"


def test_import_preserves_repeat_before_later_stop(import_client: ImportClient) -> None:
    async def arrange_visits() -> None:
        engine = make_engine(DatabaseSettings())
        try:
            async with open_session(make_session_factory(engine)) as session:
                for visit_id, stop_id in (
                    ("v7-university", "station"),
                    ("v7-finish", "university"),
                ):
                    await session.execute(
                        update(Visit)
                        .where(Visit.visit_id == visit_id)
                        .values(stop_id=stop_id)
                    )
        finally:
            await engine.dispose()

    asyncio.run(arrange_visits())
    client = import_client.http
    plan = client.get("/api/trips/t101/resolved-plan")
    assert plan.status_code == 200
    first, away, _, repeat, later = plan.json()["visits"]
    track = json.dumps(
        [
            _observation(visit["planned_at"], coordinates)
            for visit, coordinates in (
                (first, first["coordinates"]),
                (away, [65.538210, 57.150890]),
                (repeat, repeat["coordinates"]),
                (later, later["coordinates"]),
            )
        ]
    )
    created = import_client.post_track(track)
    assert created.status_code == 201, created.text
    (assignment,) = created.json()["assignments"]
    report = client.get(
        f"{created.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    stops = report.json()["stops"]
    assert [visit["status"] for visit in stops["visits"]] == [
        "confirmed",
        "unconfirmed",
        "unconfirmed",
        "confirmed",
        "confirmed",
    ]
    assert stops["confirmed_fraction"] == 0.6
    assert stops["visits"][3]["delta_s"] == 0
    assert stops["visits"][3]["schedule_status"] == "on_time"


@pytest.fixture
def shared_segment_track(catalog_plan: Response) -> str:
    start = [0.0, 0.0]
    junction = [0.001, 0]
    first_stop = [0.002, 0]
    second_stop = [0.002, 0.001]
    last_stop = [0.001, 0.001]

    async def arrange_route() -> None:
        engine = make_engine(DatabaseSettings())
        try:
            async with open_session(make_session_factory(engine)) as session:
                await session.execute(
                    update(Direction)
                    .where(Direction.direction_id == "d7-loop")
                    .values(
                        geometry={
                            "type": "LineString",
                            "coordinates": [
                                start,
                                junction,
                                first_stop,
                                second_stop,
                                last_stop,
                                junction,
                                start,
                            ],
                        }
                    )
                )
                for stop_id, (lon, lat) in (
                    ("station", start),
                    ("dk-stroitel", first_stop),
                    ("square", second_stop),
                    ("university", last_stop),
                ):
                    await session.execute(
                        update(Stop)
                        .where(Stop.stop_id == stop_id)
                        .values(longitude=lon, latitude=lat)
                    )
        finally:
            await engine.dispose()

    asyncio.run(arrange_route())
    at = datetime.fromisoformat(catalog_plan.json()["departure_at"])
    coordinates = [
        start,
        first_stop,
        second_stop,
        last_stop,
        junction,
        [0.0008, -0.002],
        [0.0005, -0.002],
        start,
    ]
    return json.dumps(
        [
            _observation((at + timedelta(seconds=index * 5)).isoformat(), point)
            for index, point in enumerate(coordinates)
        ]
    )


def test_import_locates_returning_deviation_on_a_shared_route_segment(
    import_client: ImportClient, shared_segment_track: str
) -> None:
    response = import_client.post_track(shared_segment_track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    report = import_client.http.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    (episode,) = report.json()["episodes"]
    assert episode["from_visit_id"] == "v7-university"
    assert episode["to_visit_id"] == "v7-finish"


def test_import_requires_an_observed_return_from_confirmed_deviation(
    import_client: ImportClient, catalog_plan: Response
) -> None:
    plan = catalog_plan.json()
    start = datetime.fromisoformat(plan["departure_at"])
    lon, lat = plan["visits"][0]["coordinates"]
    track = json.dumps(
        [
            _observation(
                (start + timedelta(seconds=5 * index)).isoformat(),
                [lon, lat + offset],
            )
            for index, offset in enumerate((0, -0.001, -0.00051, -0.0005, 0))
        ]
    )
    response = import_client.post_track(track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    report = import_client.http.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    (episode,) = report.json()["episodes"]
    assert episode["end_reason"] == "returned"
    assert datetime.fromisoformat(episode["ended_at"]) == start + timedelta(seconds=20)
    assert episode["duration_s"] == 15
    assert episode["return_coordinates"] == [lon, lat]


def test_import_does_not_jump_to_another_section_when_bus_backtracks(
    import_client: ImportClient, shared_segment_track: str
) -> None:
    start = datetime.fromisoformat(json.loads(shared_segment_track)[0]["observed_at"])
    coordinates = [
        [0.0, 0.0],
        [0.00198, 0.0],
        [0.00146, 0.0],
        [0.00146, -0.002],
        [0.00146, -0.002],
        [0.00198, 0.0],
    ]
    track = json.dumps(
        [
            _observation((start + timedelta(seconds=5 * index)).isoformat(), point)
            for index, point in enumerate(coordinates)
        ]
    )
    response = import_client.post_track(track)
    assert response.status_code == 201
    (assignment,) = response.json()["assignments"]
    report = import_client.http.get(
        f"{response.headers['Location']}/trips/{assignment['run_trip_id']}/report"
    )
    assert report.status_code == 200
    (episode,) = report.json()["episodes"]
    assert episode["from_visit_id"] == "v7-start"
    assert episode["to_visit_id"] == "v7-stroitel"


def _check_archive_listing(
    client: TestClient,
    sim_id: str,
    imp_id: str,
    rep_id: str,
    created_at: str,
) -> None:
    all_runs_resp = client.get("/api/runs", params={"limit": 2})
    assert all_runs_resp.status_code == 200
    page1 = all_runs_resp.json()
    assert len(page1["items"]) == 2
    assert page1["next_cursor"] is not None

    page2_resp = client.get(
        "/api/runs", params={"limit": 2, "cursor": page1["next_cursor"]}
    )
    assert page2_resp.status_code == 200
    page2 = page2_resp.json()
    combined_ids = [item["run_id"] for item in page1["items"] + page2["items"]]
    assert {sim_id, imp_id, rep_id} <= set(combined_ids)

    imp_list = client.get("/api/runs", params={"source": "import"}).json()
    assert all(item["source"] == "import" for item in imp_list["items"])
    assert any(item["run_id"] == imp_id for item in imp_list["items"])

    sim_list = client.get(
        "/api/runs",
        params={
            "source": "simulation",
            "scenario_kind": "gps_loss",
            "bus_count": 2,
            "route_id": "r7",
            "bus_id": "b2",
            "state": "completed",
        },
    ).json()
    sim_list_ids = {item["run_id"] for item in sim_list["items"]}
    assert {sim_id, rep_id} <= sim_list_ids
    assert imp_id not in sim_list_ids

    created_at_dt = datetime.fromisoformat(created_at)
    window_list = client.get(
        "/api/runs",
        params={
            "created_from": (created_at_dt - timedelta(seconds=5)).isoformat(),
            "created_to": (created_at_dt + timedelta(seconds=60)).isoformat(),
        },
    ).json()
    assert sim_id in {item["run_id"] for item in window_list["items"]}

    bad_interval = client.get(
        "/api/runs",
        params={
            "created_from": created_at_dt.isoformat(),
            "created_to": created_at_dt.isoformat(),
        },
    )
    assert bad_interval.status_code == 422

    bad_cursor = client.get("/api/runs", params={"cursor": "invalid-cursor"})
    assert bad_cursor.status_code == 422
    assert bad_cursor.json() == {"code": "invalid_cursor"}

    cursor = page1["next_cursor"]
    payload = json.loads(urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    payload["created_at"] = "2026-01-01T00:00:00"
    naive_cursor = urlsafe_b64encode(json.dumps(payload).encode()).decode()
    response = client.get("/api/runs", params={"cursor": naive_cursor})
    assert response.status_code == 422
    assert response.json() == {"code": "invalid_cursor"}

    mismatched_cursor = client.get(
        "/api/runs",
        params={"source": "import", "cursor": page1["next_cursor"]},
    )
    assert mismatched_cursor.status_code == 422
    assert mismatched_cursor.json() == {"code": "invalid_cursor"}


def test_repeat_run_and_archive_listing_with_filters_and_pagination(
    simulation_client: SimulationClient,
    import_client: ImportClient,
    simulation_settings: dict[str, object],
    scheduled_track: str,
) -> None:
    client = simulation_client.http

    sim_created = simulation_client.start(simulation_settings)
    assert sim_created.status_code == 201
    sim_id = sim_created.json()["run_id"]
    sim_loc = sim_created.headers["Location"]
    _wait_for_run(client, sim_loc, "completed")
    sim_detail = client.get(sim_loc).json()

    imp_created = import_client.post_track(scheduled_track)
    assert imp_created.status_code == 201
    imp_id = imp_created.json()["run_id"]

    asyncio.run(_clear_catalog())

    repeat_key = token_hex(16)
    repeated = simulation_client.start({"source_run_id": sim_id}, repeat_key)
    assert repeated.status_code == 201, repeated.text
    rep_id = repeated.json()["run_id"]
    assert rep_id != sim_id
    rep_loc = repeated.headers["Location"]
    _wait_for_run(client, rep_loc, "completed")
    rep_detail = client.get(rep_loc).json()
    assert rep_detail["settings"] == sim_detail["settings"]

    repeat_again = simulation_client.start({"source_run_id": sim_id}, repeat_key)
    assert repeat_again.status_code == 201
    assert repeat_again.json()["run_id"] == rep_id
    assert repeat_again.headers["Location"] == rep_loc

    conflict = simulation_client.start({"source_run_id": rep_id}, repeat_key)
    assert conflict.status_code == 409
    assert conflict.json() == {"code": "idempotency_conflict"}

    not_repeatable = simulation_client.start({"source_run_id": imp_id})
    assert not_repeatable.status_code == 409
    assert not_repeatable.json() == {"code": "run_not_repeatable"}

    missing_repeat = simulation_client.start({"source_run_id": "unknown-run-id"})
    assert missing_repeat.status_code == 404
    assert missing_repeat.json() == {"code": "run_not_found"}

    _check_archive_listing(
        client, sim_id, imp_id, rep_id, str(sim_detail["created_at"])
    )


def _check_history_endpoints(
    client: TestClient,
    sim_loc: str,
    sim_detail: dict[str, Any],
    rt_b1: str,
    imp_id: str,
) -> None:
    rec_from = datetime.fromisoformat(sim_detail["recorded_from"])
    rec_to = datetime.fromisoformat(sim_detail["recorded_to"])
    hist_resp = client.get(
        f"{sim_loc}/history",
        params={
            "from": rec_from.isoformat(),
            "to": (rec_to + timedelta(seconds=1)).isoformat(),
        },
    )
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert "from" in hist
    assert "to" in hist
    assert len(hist["trips"]) == 2
    hist_b1 = next(t for t in hist["trips"] if t["bus_id"] == "b1")
    hist_b2 = next(t for t in hist["trips"] if t["bus_id"] == "b2")
    assert len(hist_b1["points"]) > 0
    assert len(hist_b1["episodes"]) >= 1
    assert any(ev["kind"] == "deviation" for ev in hist_b1["events"])
    assert len(hist_b2["gaps"]) >= 1
    assert "from" in hist_b2["gaps"][0]
    assert "to" in hist_b2["gaps"][0]
    assert any(ev["kind"] == "gps_gap" for ev in hist_b2["events"])

    hist_single = client.get(
        f"{sim_loc}/history",
        params={
            "from": rec_from.isoformat(),
            "to": (rec_to + timedelta(seconds=1)).isoformat(),
            "run_trip_id": rt_b1,
        },
    )
    assert hist_single.status_code == 200
    assert len(hist_single.json()["trips"]) == 1
    assert hist_single.json()["trips"][0]["run_trip_id"] == rt_b1

    imp_detail = client.get(f"/api/runs/{imp_id}").json()
    imp_hist = client.get(
        f"/api/runs/{imp_id}/history",
        params={
            "from": imp_detail["recorded_from"],
            "to": (
                datetime.fromisoformat(imp_detail["recorded_to"]) + timedelta(seconds=1)
            ).isoformat(),
        },
    )
    assert imp_hist.status_code == 200
    assert len(imp_hist.json()["trips"][0]["episodes"]) == 2

    assert (
        client.get(
            f"{sim_loc}/history",
            params={"from": rec_to.isoformat(), "to": rec_from.isoformat()},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/runs/missing/history",
            params={"from": rec_from.isoformat(), "to": rec_to.isoformat()},
        ).status_code
        == 404
    )
    assert client.get(
        f"{sim_loc}/history",
        params={
            "from": rec_from.isoformat(),
            "to": rec_to.isoformat(),
            "run_trip_id": "wrong-trip",
        },
    ).json() == {"code": "run_trip_not_found"}


async def _remove_stored_reference_episodes(run_trip_id: str) -> None:
    engine = make_engine(DatabaseSettings())
    try:
        async with open_session(make_session_factory(engine)) as session:
            await session.execute(
                update(SimulationTripRow)
                .where(SimulationTripRow.run_trip_id == run_trip_id)
                .values(results=SimulationTripRow.results.op("-")("reference_episodes"))
            )
    finally:
        await engine.dispose()


def _check_archived_reference_episodes(
    client: TestClient, url: str, run_trip_id: str, expected: dict[str, Any]
) -> None:
    asyncio.run(_remove_stored_reference_episodes(run_trip_id))
    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == expected


def _check_comparison_and_analytics(  # noqa: PLR0913
    client: TestClient,
    *,
    sim_id: str,
    sim_loc: str,
    rt_b1: str,
    rt_b2: str,
    imp_id: str,
    imp_rt: str,
) -> None:
    comparison_url = f"{sim_loc}/trips/{rt_b1}/comparison"
    comp_b1_resp = client.get(comparison_url)
    assert comp_b1_resp.status_code == 200
    comp_b1 = comp_b1_resp.json()
    assert comp_b1["available"] is True
    assert comp_b1["observed"]["verdict"] == "fail"
    assert comp_b1["reference"]["verdict"] == "fail"
    reference_deviation_ids = [
        event_id
        for reason in comp_b1["reference"]["reasons"]
        if reason["rule"] == "fail_on_deviation"
        for event_id in reason["event_ids"]
    ]
    assert reference_deviation_ids
    assert reference_deviation_ids == [
        episode["event_id"] for episode in comp_b1["reference_episodes"]
    ]
    _check_archived_reference_episodes(client, comparison_url, rt_b1, comp_b1)
    assert any(ev["kind"] == "detour" for ev in comp_b1["reference_events"])
    assert any(ev["kind"] == "missed_stop" for ev in comp_b1["reference_events"])
    assert any(ev["kind"] == "deviation" for ev in comp_b1["detected_events"])
    assert any(m["status"] == "matched" for m in comp_b1["matches"])
    for side in ("reference", "detected"):
        event_ids = {event["event_id"] for event in comp_b1[f"{side}_events"]}
        matched_ids = [
            match[f"{side}_id"]
            for match in comp_b1["matches"]
            if match[f"{side}_id"] is not None
        ]
        assert len(matched_ids) == len(event_ids)
        assert set(matched_ids) == event_ids

    comp_b2_resp = client.get(f"{sim_loc}/trips/{rt_b2}/comparison")
    assert comp_b2_resp.status_code == 200
    comp_b2 = comp_b2_resp.json()
    assert comp_b2["available"] is True
    assert any(m["status"] == "unscored" for m in comp_b2["matches"])
    assert any(m["status"] == "matched" for m in comp_b2["matches"])

    comp_imp_resp = client.get(f"/api/runs/{imp_id}/trips/{imp_rt}/comparison")
    assert comp_imp_resp.status_code == 200
    comp_imp = comp_imp_resp.json()
    assert comp_imp["available"] is False
    assert comp_imp["observed"]["verdict"] == "fail"
    assert comp_imp["reference"] is None
    assert comp_imp["reference_episodes"] == []
    assert comp_imp["reference_events"] == []
    assert comp_imp["detected_events"] == []
    assert comp_imp["matches"] == []
    assert comp_imp["missing_observation_visit_ids"] == []

    analytics_sim = client.get("/api/analytics", params={"run_id": sim_id}).json()
    assert analytics_sim["totals"]["completed"] == 2
    assert analytics_sim["totals"]["failed"] >= 1
    assert analytics_sim["totals"]["deviations"] >= 1
    assert analytics_sim["totals"]["matched"] >= 2
    assert len(analytics_sim["trips"]) == 2

    analytics_p1 = client.get(
        "/api/analytics", params={"run_id": sim_id, "limit": 1}
    ).json()
    assert len(analytics_p1["trips"]) == 1
    assert analytics_p1["next_cursor"] is not None
    analytics_p2 = client.get(
        "/api/analytics",
        params={
            "run_id": sim_id,
            "limit": 1,
            "cursor": analytics_p1["next_cursor"],
        },
    ).json()
    assert len(analytics_p2["trips"]) == 1
    assert analytics_p2["next_cursor"] is None
    assert (
        analytics_p1["trips"][0]["run_trip_id"]
        != analytics_p2["trips"][0]["run_trip_id"]
    )
    assert analytics_p1["totals"] == analytics_sim["totals"]


def _check_dataset_exports(
    client: TestClient, sim_loc: str, rt_b1: str, imp_id: str
) -> None:
    gps_json = client.get(
        f"{sim_loc}/datasets/gps",
        params={"run_trip_id": rt_b1},
        headers={"Accept": "application/json"},
    )
    assert gps_json.status_code == 200
    assert gps_json.headers["Vary"] == "Accept"
    assert "attachment" in gps_json.headers["Content-Disposition"]
    assert len(gps_json.json()) > 0
    assert gps_json.json()[0]["run_trip_id"] == rt_b1

    gps_csv = client.get(
        f"{sim_loc}/datasets/gps",
        params={"run_trip_id": rt_b1},
        headers={"Accept": "text/csv"},
    )
    assert gps_csv.status_code == 200
    assert gps_csv.headers["content-type"].startswith("text/csv")
    assert gps_csv.headers["Content-Disposition"] == 'attachment; filename="gps.csv"'
    csv_lines = gps_csv.text.splitlines()
    expected_gps_header = (
        "run_id,run_trip_id,trip_id,route_id,direction_id,plan_version,bus_id,"
        "seq,observed_at,longitude,latitude,speed_mps,heading_deg"
    )
    assert csv_lines[0] == expected_gps_header
    assert len(csv_lines) == len(gps_json.json()) + 1

    ref_csv = client.get(
        f"{sim_loc}/datasets/reference-events",
        headers={"Accept": "text/csv"},
    )
    assert ref_csv.status_code == 200
    ref_lines = ref_csv.text.splitlines()
    expected_ref_header = (
        "run_id,run_trip_id,trip_id,route_id,direction_id,plan_version,bus_id,"
        "event_id,scenario_id,kind,started_at,ended_at,longitude,latitude,visit_id"
    )
    assert ref_lines[0] == expected_ref_header
    assert len(ref_lines) > 1

    imp_ref_json = client.get(f"/api/runs/{imp_id}/datasets/reference-events")
    assert imp_ref_json.status_code == 200
    assert imp_ref_json.json() == []
    imp_ref_csv = client.get(
        f"/api/runs/{imp_id}/datasets/reference-events",
        headers={"Accept": "text/csv"},
    )
    assert imp_ref_csv.status_code == 200
    assert len(imp_ref_csv.text.splitlines()) == 1

    det_csv = client.get(
        f"{sim_loc}/datasets/detected-events",
        headers={"Accept": "text/csv"},
    )
    assert det_csv.status_code == 200
    det_lines = det_csv.text.splitlines()
    expected_det_header = (
        "run_id,run_trip_id,trip_id,route_id,direction_id,plan_version,bus_id,"
        "event_id,kind,started_at,ended_at,longitude,latitude,visit_id"
    )
    assert det_lines[0] == expected_det_header
    assert len(det_lines) > 1

    bad_accept = client.get(
        f"{sim_loc}/datasets/gps", headers={"Accept": "application/xml"}
    )
    assert bad_accept.status_code == 406
    assert bad_accept.json() == {"code": "unsupported_format"}

    excluded = client.get(
        f"{sim_loc}/datasets/gps",
        headers={"Accept": "application/json;q=0, */*"},
    )
    assert excluded.status_code == 200
    assert excluded.headers["content-type"].startswith("text/csv")


def test_history_comparison_analytics_and_dataset_exports(
    simulation_client: SimulationClient,
    import_client: ImportClient,
    simulation_settings: dict[str, object],
    diverted_track: str,
) -> None:
    client = simulation_client.http
    simulation_settings["rules"] = {
        **IMPORT_RULES,
        "fail_on_deviation": True,
        "fail_on_schedule_violation": True,
    }
    simulation_settings["scenario"] = [
        {
            "scenario_id": "detour-b1",
            "bus_id": "b1",
            "kind": "detour",
            "exit_node_id": 101002,
            "rejoin_node_id": 101004,
        },
        {
            "scenario_id": "loss-b2",
            "bus_id": "b2",
            "kind": "gps_loss",
            "offset_s": 120,
            "duration_s": 240,
        },
        {
            "scenario_id": "traffic-b2",
            "bus_id": "b2",
            "kind": "traffic",
            "offset_s": 10,
            "duration_s": 30,
            "speed_factor": 0.5,
        },
    ]

    sim_created = simulation_client.start(simulation_settings)
    assert sim_created.status_code == 201
    sim_id = sim_created.json()["run_id"]
    sim_loc = sim_created.headers["Location"]
    _wait_for_run(client, sim_loc, "completed")
    sim_detail = client.get(sim_loc).json()
    trips_by_bus = {t["bus_id"]: t["run_trip_id"] for t in sim_detail["assignments"]}
    rt_b1 = trips_by_bus["b1"]
    rt_b2 = trips_by_bus["b2"]

    imp_created = import_client.post_track(diverted_track)
    assert imp_created.status_code == 201
    imp_id = imp_created.json()["run_id"]
    imp_rt = imp_created.json()["assignments"][0]["run_trip_id"]

    _check_history_endpoints(client, sim_loc, sim_detail, rt_b1, imp_id)
    _check_comparison_and_analytics(
        client,
        sim_id=sim_id,
        sim_loc=sim_loc,
        rt_b1=rt_b1,
        rt_b2=rt_b2,
        imp_id=imp_id,
        imp_rt=imp_rt,
    )
    _check_dataset_exports(client, sim_loc, rt_b1, imp_id)


def test_repeat_uses_archive_after_catalog_change(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    created = simulation_client.start(simulation_settings)
    assert created.status_code == 201
    original = created.headers["Location"]
    stopped = client.patch(original, json={"state": "stopped"}).json()
    asyncio.run(_clear_catalog())
    key = token_hex(16)
    command = {"source_run_id": created.json()["run_id"]}
    repeat = simulation_client.start(command, key)
    assert repeat.status_code == 201, repeat.text
    location = repeat.headers["Location"]
    assert location != original
    assert simulation_client.start(command, key).headers["Location"] == location
    assert simulation_client.start(simulation_settings, key).status_code == 409
    assert client.get(original).json() == stopped
    data = client.get(location).json()
    assert data["settings"] == simulation_settings
    for old, new in zip(stopped["assignments"], data["assignments"], strict=True):
        assert old["run_trip_id"] != new["run_trip_id"]
        old_plan = client.get(f"{original}/trips/{old['run_trip_id']}/plan")
        new_plan = client.get(f"{location}/trips/{new['run_trip_id']}/plan")
        assert new_plan.status_code == old_plan.status_code == 200
        assert new_plan.json() == old_plan.json()


def test_archive_combines_filters_and_preserves_page_order(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    oldest = simulation_client.start(simulation_settings)
    newest = simulation_client.start(simulation_settings)
    first, second = [
        client.patch(r.headers["Location"], json={"state": "stopped"}).json()
        for r in (oldest, newest)
    ]
    params = {
        "created_from": first["created_at"],
        "route_id": first["route_ids"][0],
        "bus_id": "b2",
        "bus_count": "2",
        "state": "stopped",
        "source": "simulation",
        "scenario_kind": "gps_loss",
        "limit": "1",
    }
    page = client.get("/api/runs", params=params)
    assert page.status_code == 200, page.text
    assert [item["run_id"] for item in page.json()["items"]] == [second["run_id"]]
    cursor = page.json()["next_cursor"]
    last = client.get("/api/runs", params={**params, "cursor": cursor}).json()
    assert [item["run_id"] for item in last["items"]] == [first["run_id"]]
    assert last["next_cursor"] is None
    before_first = {**params, "created_to": first["created_at"]}
    before_first["created_from"] = (
        datetime.fromisoformat(first["created_at"]) - timedelta(microseconds=1)
    ).isoformat()
    assert client.get("/api/runs", params=before_first).json() == {
        "items": [],
        "next_cursor": None,
    }
    for key, value in (
        ("route_id", "missing"),
        ("bus_id", "missing"),
        ("bus_count", "1"),
        ("state", "completed"),
        ("source", "import"),
        ("scenario_kind", "traffic"),
    ):
        empty = client.get("/api/runs", params={**params, key: value})
        assert empty.json() == {"items": [], "next_cursor": None}
    assert (
        client.get(
            "/api/runs", params={**params, "bus_id": "other", "cursor": cursor}
        ).status_code
        == 422
    )


def test_import_archive_history_and_repeat_refusal(
    import_client: ImportClient, scheduled_track: str
) -> None:
    client = import_client.http
    imported = import_client.post_track(scheduled_track)
    location = imported.headers["Location"]
    detail = client.get(location).json()
    params = {"source": "import", "created_from": detail["created_at"], "bus_id": "b1"}
    found = client.get("/api/runs", params=params).json()["items"]
    assert found[0]["run_id"] == detail["run_id"]
    history = client.get(
        f"{location}/history",
        params={"from": detail["recorded_from"], "to": detail["recorded_to"]},
    )
    assert history.status_code == 200, history.text
    points = history.json()["trips"][0]["points"]
    assert points[0]["seq"] == 1
    assert len(points) == len(json.loads(scheduled_track)) - 1
    rejected = client.post("/api/runs", json={"source_run_id": detail["run_id"]})
    assert rejected.status_code == 409
    assert rejected.json() == {"code": "run_not_repeatable"}


def test_export_simulation_datasets(
    simulation_client: SimulationClient, simulation_settings: dict[str, object]
) -> None:
    client = simulation_client.http
    # Keep some GPS data for both buses and generate reference and detected gaps.
    simulation_settings["scenario"] = [
        {
            "scenario_id": "gap",
            "kind": "gps_loss",
            "bus_id": "b2",
            "offset_s": 20,
            "duration_s": 180,
        }
    ]
    response = simulation_client.start(simulation_settings)
    location = response.headers["Location"]
    run = _wait_for_run(client, location, "completed").json()
    for dataset in ("gps", "reference-events", "detected-events"):
        url = f"{location}/datasets/{dataset}"
        records = client.get(url).json()
        assert records
        assert all(row["run_id"] == run["run_id"] for row in records)
        if dataset == "gps":
            assert {row["bus_id"] for row in records} == {"b1", "b2"}
        if dataset == "reference-events":
            gaps = [row for row in records if row["scenario_id"] == "gap"]
            assert len(gaps) == 1
            assert gaps[0]["started_at"] < gaps[0]["ended_at"]
        for trip in run["assignments"]:
            params = {"run_trip_id": trip["run_trip_id"]}
            expected = [
                row for row in records if row["run_trip_id"] == trip["run_trip_id"]
            ]
            assert client.get(url, params=params).json() == expected
            assert all(
                row["bus_id"] == trip["bus_id"] and row["trip_id"] == trip["trip_id"]
                for row in expected
            )
            file = client.get(url, params=params, headers={"Accept": "text/csv"})
            assert (
                file.headers["Content-Disposition"]
                == f'attachment; filename="{dataset}.csv"'
            )
            assert file.headers["Vary"] == "Accept"
            reader = csv.DictReader(StringIO(file.text))
            assert reader.fieldnames
            assert "longitude" in reader.fieldnames
            assert [row["run_trip_id"] for row in reader] == [
                row["run_trip_id"] for row in expected
            ]


def test_export_imported_track_and_reject_foreign_trip(
    import_client: ImportClient, scheduled_track: str
) -> None:
    first = import_client.post_track(scheduled_track)
    other = import_client.post_track(scheduled_track)
    url = first.headers["Location"] + "/datasets"
    client = import_client.http
    points = client.get(url + "/gps").json()
    assert len(points) == len(json.loads(scheduled_track))
    assert [p["seq"] for p in points] == list(range(1, len(points) + 1))
    for dataset in ("gps", "reference-events", "detected-events"):
        foreign = client.get(
            f"{url}/{dataset}",
            params={"run_trip_id": other.json()["assignments"][0]["run_trip_id"]},
        )
        assert foreign.status_code == 404
        assert foreign.json() == {"code": "run_trip_not_found"}
    assert client.get(url + "/reference-events").json() == []
    header = client.get(url + "/reference-events", headers={"Accept": "text/csv"}).text
    assert header.splitlines() == [
        "run_id,run_trip_id,trip_id,route_id,direction_id,plan_version,bus_id,event_id,scenario_id,kind,started_at,ended_at,longitude,latitude,visit_id"
    ]
    assert (
        client.get(url + "/gps", headers={"Accept": "application/xml"}).status_code
        == 406
    )
    assert client.get("/api/runs/unknown/datasets/gps").status_code == 404
