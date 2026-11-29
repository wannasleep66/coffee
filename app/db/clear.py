import asyncio

from app.core.config import DatabaseSettings
from app.db.models import Base
from app.db.session import make_engine
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.runs import models as _run_models  # noqa: F401
from app.modules.trip_plans import models as _trip_plans_models  # noqa: F401


async def clear_database() -> None:
    engine = make_engine(DatabaseSettings())
    try:
        async with engine.begin() as connection:
            format_table = connection.dialect.identifier_preparer.format_table
            tables = ", ".join(
                format_table(table) for table in Base.metadata.sorted_tables
            )
            await connection.exec_driver_sql(
                f"TRUNCATE TABLE {tables} RESTART IDENTITY"
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(clear_database())
