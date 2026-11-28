from dishka import BaseScope, Provider, Scope, provide

from app.modules.simulator.service import SimulatorService


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def service(self) -> SimulatorService:
        return SimulatorService()
