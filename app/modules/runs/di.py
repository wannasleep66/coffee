import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from dishka import AsyncContainer, BaseScope, Provider, Scope, provide
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.worker import SimulationWorker
from app.db.session import open_session
from app.modules.realtime.transport import RealtimeTransport
from app.modules.runs.live import LiveRunService
from app.modules.runs.live_outbox import LiveOutboxPublisher
from app.modules.runs.live_updates import SimulationWrites
from app.modules.runs.repository import RunRepository
from app.modules.runs.service import RunService
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.runs.simulation_service import (
    SimulationService,
    SnapshotReader,
    SnapshotServices,
)
from app.modules.runs.worker import SimulationRecorder
from app.modules.simulator.stream import Simulator
from app.modules.trip_plans.repository import TripPlanRepository
from app.modules.trip_plans.service import TripPlanService


@dataclass(frozen=True)
class RunWriteServices:
    imports: RunService
    simulations: SimulationService
    worker: SimulationWorker


async def run_write_services(request: Request) -> AsyncIterator[RunWriteServices]:
    # Commit before returning the HTTP response or starting background work.
    root: AsyncContainer = request.app.state.dishka_container
    async with root({Request: request}, scope=Scope.REQUEST) as container:
        yield RunWriteServices(
            await container.get(RunService),
            await container.get(SimulationService),
            await container.get(SimulationWorker),
        )


class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def repository(self, session: AsyncSession) -> RunRepository:
        return RunRepository(session=session)

    @provide
    def service(
        self,
        repository: RunRepository,
        plans: TripPlanService,
        simulations: SimulationRepository,
        read_snapshot: SnapshotReader,
    ) -> RunService:
        return RunService(
            repository=repository,
            plans=plans,
            simulations=simulations,
            read_snapshot=read_snapshot,
        )

    @provide
    def simulation_repository(self, session: AsyncSession) -> SimulationRepository:
        return SimulationRepository(session)

    @provide
    def simulation_service(
        self,
        repository: SimulationRepository,
        imports: RunRepository,
        read_snapshot: SnapshotReader,
    ) -> SimulationService:
        return SimulationService(repository, imports, read_snapshot)

    @provide(scope=Scope.APP)
    def snapshot_reader(
        self, factory: async_sessionmaker[AsyncSession]
    ) -> SnapshotReader:
        @asynccontextmanager
        async def reader() -> AsyncIterator[SnapshotServices]:
            # Plan data and live state each span several queries.
            async with open_session(factory) as session:
                _connection = await session.connection(
                    execution_options={"isolation_level": "REPEATABLE READ"}
                )
                yield SnapshotServices(
                    SimulationRepository(session),
                    RunRepository(session),
                    TripPlanService(TripPlanRepository(session)),
                )

        return reader

    @provide(scope=Scope.APP)
    def simulator(self) -> Simulator:
        return Simulator()

    @provide(scope=Scope.APP)
    def live_service(self, read_snapshot: SnapshotReader) -> LiveRunService:
        return LiveRunService(read_snapshot)

    @provide(scope=Scope.APP)
    async def publisher(
        self, factory: async_sessionmaker[AsyncSession], transport: RealtimeTransport
    ) -> AsyncIterator[LiveOutboxPublisher]:
        publisher = LiveOutboxPublisher(factory, transport)
        task = asyncio.create_task(publisher.run(), name="run-publications")
        try:
            yield publisher
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    @provide(scope=Scope.APP)
    def updates(
        self, factory: async_sessionmaker[AsyncSession], publisher: LiveOutboxPublisher
    ) -> SimulationWrites:
        return SimulationWrites(factory, publisher)

    @provide(scope=Scope.APP)
    def recorder(
        self,
        factory: async_sessionmaker[AsyncSession],
        simulator: Simulator,
        updates: SimulationWrites,
    ) -> SimulationRecorder:
        return SimulationRecorder(factory, simulator, updates)

    @provide(scope=Scope.APP)
    async def worker(
        self, recorder: SimulationRecorder
    ) -> AsyncIterator[SimulationWorker]:
        worker = SimulationWorker(recorder)
        try:
            yield worker
        finally:
            await worker.close()
