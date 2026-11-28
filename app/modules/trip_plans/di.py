from dishka import BaseScope, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.trip_plans.repository import TripPlanRepository
from app.modules.trip_plans.service import TripPlanService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def repository(self, session: AsyncSession) -> TripPlanRepository:
        return TripPlanRepository(session=session)

    @provide
    def service(self, repository: TripPlanRepository) -> TripPlanService:
        return TripPlanService(repository=repository)
