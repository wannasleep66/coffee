import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError

from app.modules.runs.worker import SimulationRecorder

_logger = logging.getLogger(__name__)


class SimulationWorker:
    def __init__(self, recorder: SimulationRecorder) -> None:
        self.recorder = recorder
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.recovery: asyncio.Task[None] | None = None

    async def resume(self) -> None:
        self.recovery = asyncio.create_task(self._resume(), name="resume-simulations")

    async def _resume(self) -> None:
        while True:
            try:
                run_ids = await self.recorder.running_ids()
            except (SQLAlchemyError, OSError):
                _logger.debug("Simulation storage is unavailable", exc_info=True)
                await asyncio.sleep(2)
                continue
            for run_id in run_ids:
                await self.start(run_id)
            return

    async def start(self, run_id: str) -> None:
        if run_id not in self.tasks:
            task = asyncio.create_task(self._run(run_id), name=f"simulation-{run_id}")
            self.tasks[run_id] = task

    async def stop(self, run_id: str) -> None:
        if (task := self.tasks.get(run_id)) is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def close(self) -> None:
        if self.recovery is not None:
            self.recovery.cancel()
            await asyncio.gather(self.recovery, return_exceptions=True)
        await asyncio.gather(*(self.stop(run_id) for run_id in tuple(self.tasks)))

    async def _run(self, run_id: str) -> None:
        try:
            await self.recorder.record(run_id)
        except Exception:
            _logger.exception("Simulation %s failed", run_id)
            try:
                await self.recorder.fail(run_id)
            except Exception:
                _logger.exception("Could not save failure of simulation %s", run_id)
        finally:
            self.tasks.pop(run_id, None)
