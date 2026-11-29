from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.server import setup_server
from app.modules.auth.models import User
from app.modules.auth.passwords import hash_password

TEST_SECRET = token_hex(32)


AUTH_SECRET = token_hex(32)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("CENTRIFUGO_TOKEN_SECRET", TEST_SECRET)
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("CENTRIFUGO_API_KEY", "test")
    app = setup_server().config.app
    assert isinstance(app, FastAPI)
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    ("database_error", "cache_error", "status"),
    [
        (None, None, "ok"),
        (ConnectionRefusedError(), None, "error"),
        (None, RedisError(), "error"),
    ],
)
def test_health(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    database_error: Exception | None,
    cache_error: Exception | None,
    status: str,
) -> None:
    monkeypatch.setattr(AsyncSession, "execute", AsyncMock(side_effect=database_error))
    monkeypatch.setattr(Redis, "ping", AsyncMock(side_effect=cache_error))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": status}


def test_realtime_token(client: TestClient) -> None:
    access = jwt.encode(
        {"sub": "operator-7", "exp": datetime.now(UTC) + timedelta(minutes=2)},
        AUTH_SECRET,
        algorithm="HS256",
    )
    response = client.post(
        "/api/realtime/subscription", headers={"Authorization": f"Bearer {access}"}
    )
    assert response.status_code == 200
    claims = jwt.decode(
        response.json()["token"],
        TEST_SECRET,
        algorithms=["HS256"],
        options={"require": ["sub", "exp"]},
    )
    assert claims["sub"] == "operator-7"
    assert response.headers["cache-control"] == "no-store"


def test_subscription_requires_session(client: TestClient) -> None:
    assert client.post("/api/realtime/subscription").status_code == 401
    response = client.post(
        "/api/realtime/subscription", headers={"Authorization": "Bearer invalid"}
    )
    assert response.status_code == 401


@pytest.mark.parametrize("expired", [True, False], ids=["expired", "realtime-key"])
def test_subscription_rejects_invalid_session(
    client: TestClient, *, expired: bool
) -> None:
    ttl = timedelta(minutes=-1 if expired else 1)
    token = jwt.encode(
        {"sub": "operator-7", "exp": datetime.now(UTC) + ttl},
        AUTH_SECRET if expired else TEST_SECRET,
        algorithm="HS256",
    )
    response = client.post(
        "/api/realtime/subscription", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


def test_internal_session(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    password = token_hex(16)
    monkeypatch.setattr(
        AsyncSession,
        "scalar",
        AsyncMock(
            return_value=User(username="admin", password_hash=hash_password(password))
        ),
    )
    assert client.get("/api/session").status_code == 401
    assert client.get("/api/runs").status_code == 401
    assert client.post("/api/runs", json={}).status_code == 401
    assert (
        client.post(
            "/api/session", json={"username": "admin", "password": "wrong"}
        ).status_code
        == 401
    )
    login = client.post(
        "/api/session", json={"username": "admin", "password": password}
    )
    assert login.status_code == 204
    assert "HttpOnly" in login.headers["set-cookie"]
    assert client.get("/api/session").status_code == 204
    assert client.delete("/api/session").status_code == 204
    assert client.get("/api/session").status_code == 401
