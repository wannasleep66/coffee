from typing import ClassVar

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.schemas import ErrorSchema


class AppError(Exception):
    status_code: ClassVar[int] = status.HTTP_500_INTERNAL_SERVER_ERROR

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class EntityNotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND


class EntityConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT


class DomainValidationError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN


class NotAcceptableError(AppError):
    status_code = status.HTTP_406_NOT_ACCEPTABLE


def use_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorSchema(code=exc.code).model_dump(),
            headers={"WWW-Authenticate": "Bearer"}
            if isinstance(exc, UnauthorizedError)
            else None,
        )
