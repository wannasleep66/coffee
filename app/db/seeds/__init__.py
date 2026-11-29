from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DatabaseSettings
from app.db.seeds.admin import seed_admin
from app.db.seeds.trip_plans import seed_trip_plans
from app.db.session import make_engine, make_session_factory, open_session


@dataclass(frozen=True)
class Seed:
    description: str
    apply: Callable[[AsyncSession], Awaitable[bool]]


SEEDS = {
    "admin": Seed("Администратор рабочего кабинета", seed_admin),
    "trip-plans": Seed(
        "Демонстрационный каталог автобусных маршрутов Тюмени", seed_trip_plans
    ),
}


async def apply_seeds(*seeds: Seed) -> list[bool]:
    engine = make_engine(DatabaseSettings())
    try:
        async with open_session(make_session_factory(engine)) as session:
            return [await seed.apply(session) for seed in seeds]
    finally:
        await engine.dispose()


async def apply_seed(seed: Seed) -> bool:
    (applied,) = await apply_seeds(seed)
    return applied
