from dishka import BaseScope, Provider, Scope, provide

from app.modules.route_deviations.service import RouteDeviationService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def service(self) -> RouteDeviationService:
        return RouteDeviationService()
