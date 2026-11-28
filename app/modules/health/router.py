from asyncio import timeout

from asyncpg.exceptions import PostgresError  # type: ignore[import-untyped]
from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.health.schemas import HealthResponse

router = APIRouter(prefix="/api")


@router.get("/health")
@inject
async def health(
    database: FromDishka[AsyncSession], cache: FromDishka[Redis]
) -> HealthResponse:
    try:
        async with timeout(3):
            await database.execute(text("SELECT VERSION()"))
            await cache.ping()
    except (SQLAlchemyError, PostgresError, RedisError, OSError):
        return HealthResponse(status="error")
    return HealthResponse(status="ok")
