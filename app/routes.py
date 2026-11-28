from fastapi import FastAPI

from app.modules.health.router import router as health_router
from app.modules.realtime.router import router as realtime_router


def use_routes(app: FastAPI) -> None:
    app.include_router(health_router)
    app.include_router(realtime_router)
