from dishka import AsyncContainer, Provider, make_async_container
from dishka.integrations.fastapi import FastapiProvider

from app.core.cache import CacheProvider
from app.core.di import SettingsProvider
from app.core.encryptor import SecurityProvider
from app.db.di import DatabaseProvider
from app.modules.auth.di import ModuleProvider as AuthModuleProvider
from app.modules.realtime.di import ModuleProvider as RealtimeModuleProvider
from app.modules.route_deviations.di import (
    ModuleProvider as RouteDeviationModuleProvider,
)
from app.modules.runs.di import ModuleProvider as RunModuleProvider
from app.modules.simulator.di import ModuleProvider as SimulatorModuleProvider
from app.modules.stop_control.di import ModuleProvider as StopControlModuleProvider
from app.modules.trip_plans.di import ModuleProvider as TripPlanModuleProvider
from app.modules.trip_verdict.di import ModuleProvider as TripVerdictModuleProvider


def make_container(*providers: Provider) -> AsyncContainer:
    return make_async_container(
        FastapiProvider(),
        SettingsProvider(),
        SecurityProvider(),
        CacheProvider(),
        DatabaseProvider(),
        AuthModuleProvider(),
        RealtimeModuleProvider(),
        RouteDeviationModuleProvider(),
        RunModuleProvider(),
        SimulatorModuleProvider(),
        StopControlModuleProvider(),
        TripPlanModuleProvider(),
        TripVerdictModuleProvider(),
        *providers,
    )
