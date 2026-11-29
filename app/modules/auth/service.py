from asyncio import to_thread

from app.core.encryptor import Session
from app.core.errors import UnauthorizedError
from app.modules.auth.passwords import verify_password
from app.modules.auth.repository import UserRepository


class AuthService:
    def __init__(self, repository: UserRepository) -> None:
        self.repository = repository

    async def authenticate(self, username: str, password: str) -> Session:
        user = await self.repository.find_credentials(username)
        if user is None or not await to_thread(
            verify_password, password, user.password_hash
        ):
            code = "invalid_credentials"
            raise UnauthorizedError(code)
        return Session(subject=user.username)
