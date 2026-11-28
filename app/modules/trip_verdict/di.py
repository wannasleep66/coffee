from dishka import BaseScope, Provider, Scope, provide

from app.modules.trip_verdict.service import TripVerdictService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def service(self) -> TripVerdictService:
        return TripVerdictService()
