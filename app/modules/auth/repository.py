from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.domain import UserCredentials
from app.modules.auth.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_credentials(self, username: str) -> UserCredentials | None:
        row = await self.session.scalar(select(User).where(User.username == username))
        if row is None:
            return None
        return UserCredentials(username=row.username, password_hash=row.password_hash)
