from fastapi import Depends, FastAPI

from app.core.security import get_session
from app.modules.auth.router import router as auth_router
from app.modules.health.router import router as health_router
from app.modules.realtime.events import add_event_schemas
from app.modules.realtime.router import router as realtime_router
from app.modules.runs.router import (
    analytics_router,
    public_router,
    router as run_router,
)
from app.modules.runs.schemas import RepeatSettingsSchema, RunRequestSchema
from app.modules.trip_plans.router import router as trip_plan_router


def use_routes(app: FastAPI) -> None:
    app.include_router(health_router)
    app.include_router(realtime_router)
    app.include_router(auth_router)
    app.include_router(public_router)
    protected = [Depends(get_session)]
    app.include_router(run_router, dependencies=protected)
    app.include_router(analytics_router, dependencies=protected)
    app.include_router(trip_plan_router, dependencies=protected)
    add_event_schemas(app, RunRequestSchema, RepeatSettingsSchema)
