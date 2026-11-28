from dishka import BaseScope, Provider, Scope, provide

from app.modules.stop_control.service import StopControlService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def service(self) -> StopControlService:
        return StopControlService()
