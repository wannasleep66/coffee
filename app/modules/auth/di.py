from dishka import BaseScope, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.repository import UserRepository
from app.modules.auth.service import AuthService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def repository(self, session: AsyncSession) -> UserRepository:
        return UserRepository(session=session)

    @provide
    def service(self, repository: UserRepository) -> AuthService:
        return AuthService(repository=repository)
