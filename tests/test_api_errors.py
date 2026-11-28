import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import (
    AppError,
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
    ForbiddenError,
    UnauthorizedError,
    use_exception_handlers,
)


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (EntityNotFoundError("route_not_found"), 404),
        (EntityConflictError("route_already_exists"), 409),
        (DomainValidationError("invalid_stop_order"), 422),
        (UnauthorizedError("session_required"), 401),
        (ForbiddenError("permission_denied"), 403),
    ],
)
def test_app_error_response(error: AppError, expected_status: int) -> None:
    app = FastAPI()
    use_exception_handlers(app)

    @app.get("/")
    async def endpoint() -> None:
        raise error

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == expected_status
    assert response.json() == {"code": error.code}
    if expected_status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"
