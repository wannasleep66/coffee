from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import AuthSettings
from app.modules.auth.models import User
from app.modules.auth.passwords import hash_password


async def seed_admin(session: AsyncSession) -> bool:
    if (
        await session.scalar(select(User.id).where(User.username == "admin"))
        is not None
    ):
        return False
    password = AuthSettings().admin_password.get_secret_value()
    if not password:
        message = "Задайте AUTH_ADMIN_PASSWORD в .env перед запуском сида admin"
        raise ValueError(message)
    statement = (
        insert(User)
        .values(username="admin", password_hash=hash_password(password))
        .on_conflict_do_nothing(index_elements=[User.username])
        .returning(User.id)
    )
    return await session.scalar(statement) is not None
