import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from app.core.config import DatabaseSettings
from app.db.models import Base
from app.db.session import make_engine
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.runs import models as _run_models  # noqa: F401
from app.modules.trip_plans import models as _trip_plans_models  # noqa: F401

target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = make_engine(DatabaseSettings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=DatabaseSettings().dsn, target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_online())
