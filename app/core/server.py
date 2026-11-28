from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from dishka import AsyncContainer
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI

from app.core.config import AppSettings, Settings
from app.core.errors import use_exception_handlers
from app.core.worker import SimulationWorker
from app.di import make_container
from app.routes import use_routes


def setup_server(
    container: AsyncContainer | None = None, *, resume_simulations: bool = False
) -> uvicorn.Server:
    settings = AppSettings()
    container = container if container is not None else make_container()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            await container.get(Settings)
            if resume_simulations:
                worker = await container.get(SimulationWorker)
                await worker.resume()
            yield
        finally:
            await container.close()

    app = FastAPI(title=settings.name, lifespan=lifespan)
    use_exception_handlers(app)
    use_routes(app)
    setup_dishka(container, app)
    config = uvicorn.Config(app, host=settings.host, port=settings.port)
    return uvicorn.Server(config)
