from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.modules.simulator.domain import (
    ActualPosition,
    ActualVisit,
    AssignedTrip,
    GpsPoint,
    GroundTruth,
    ReferenceEvent,
    SimulatedTripExecution,
    SimulationRunResult,
    SimulationStart,
    SimulationStop,
    SimulationStreamEvent,
    TripFinished,
)
from app.modules.simulator.engine import (
    build_simulation_event_stream,
    simulate_run,
)


@dataclass
class _ActiveRunState:
    start: SimulationStart
    full_result: SimulationRunResult
    state: Literal["running", "completed", "stopped"] = "running"
    current_clock_index: int = -1
    stopped_at: datetime | None = field(default=None)

    def current_snapshot(self) -> SimulationRunResult:
        if self.state == "completed":
            return self.full_result

        if self.current_clock_index < 0:
            cutoff = self.full_result.clocks[0].simulation_at
        else:
            idx = min(
                self.current_clock_index,
                len(self.full_result.clocks) - 1,
            )
            cutoff = self.full_result.clocks[idx].simulation_at

        emitted_clocks = tuple(
            c for c in self.full_result.clocks if c.simulation_at <= cutoff
        )
        sliced_trips: list[SimulatedTripExecution] = []
        for trip in self.full_result.trips:
            pts = tuple(p for p in trip.gps_points if p.observed_at <= cutoff)
            path = tuple(pos for pos in trip.ground_truth.path if pos.at <= cutoff)
            actual_end = path[-1].at if path else trip.started.actual_start
            visits = tuple(
                ActualVisit(
                    visit_id=v.visit_id,
                    actual_at=(
                        v.actual_at
                        if v.actual_at is not None and v.actual_at <= cutoff
                        else None
                    ),
                )
                for v in trip.ground_truth.visits
            )
            is_trip_done = (
                trip.finished is not None and trip.finished.finished_at <= cutoff
            )
            events: list[ReferenceEvent] = []
            for ev in trip.ground_truth.events:
                if ev.started_at > cutoff:
                    continue
                if ev.kind == "missed_stop" and not is_trip_done:
                    continue
                ended_at = min(ev.ended_at, cutoff) if ev.ended_at is not None else None
                events.append(
                    ReferenceEvent(
                        run_id=ev.run_id,
                        run_trip_id=ev.run_trip_id,
                        bus_id=ev.bus_id,
                        trip_id=ev.trip_id,
                        route_id=ev.route_id,
                        direction_id=ev.direction_id,
                        plan_version=ev.plan_version,
                        event_id=ev.event_id,
                        scenario_id=ev.scenario_id,
                        kind=ev.kind,
                        started_at=ev.started_at,
                        ended_at=ended_at,
                        coordinates=ev.coordinates,
                        visit_id=ev.visit_id,
                    )
                )

            trip_state: Literal["scheduled", "running", "completed", "interrupted"]
            if is_trip_done:
                trip_state = "completed"
            elif self.state == "stopped":
                trip_state = "interrupted"
            elif cutoff < trip.started.actual_start:
                trip_state = "scheduled"
            else:
                trip_state = "running"

            exec_copy = AssignedTrip(
                run_id=trip.execution.run_id,
                run_trip_id=trip.execution.run_trip_id,
                bus_id=trip.execution.bus_id,
                trip_id=trip.execution.trip_id,
                route_id=trip.execution.route_id,
                direction_id=trip.execution.direction_id,
                plan_version=trip.execution.plan_version,
                state=trip_state,
            )
            gt_copy = GroundTruth(
                run_id=trip.ground_truth.run_id,
                run_trip_id=trip.ground_truth.run_trip_id,
                actual_start=trip.ground_truth.actual_start,
                actual_end=actual_end,
                path=path
                or (
                    ActualPosition(
                        at=trip.ground_truth.actual_start,
                        coordinates=trip.ground_truth.path[0].coordinates,
                    ),
                ),
                visits=visits,
                events=tuple(events),
            )
            fin_copy: TripFinished | None = trip.finished if is_trip_done else None
            sliced_trips.append(
                SimulatedTripExecution(
                    execution=exec_copy,
                    started=trip.started,
                    gps_points=pts,
                    ground_truth=gt_copy,
                    finished=fin_copy,
                )
            )

        return SimulationRunResult(
            run_id=self.start.run_id,
            state=self.state,
            clocks=emitted_clocks,
            trips=tuple(sliced_trips),
        )


class SimulatorService:
    def __init__(self) -> None:
        self._runs: dict[str, _ActiveRunState] = {}

    def generate(
        self,
        start: SimulationStart,
        stop_after_s: float | None = None,
    ) -> SimulationRunResult:
        result = simulate_run(start=start, stop_after_s=stop_after_s)
        self._runs[start.run_id] = _ActiveRunState(
            start=start,
            full_result=result,
            state=result.state,
            current_clock_index=len(result.clocks) - 1,
        )
        return result

    def start_run(self, start: SimulationStart) -> SimulationRunResult:
        full_result = simulate_run(start=start)
        active = _ActiveRunState(
            start=start,
            full_result=full_result,
            state="running",
            current_clock_index=0,
        )
        if len(full_result.clocks) <= 1:
            active.state = "completed"
        self._runs[start.run_id] = active
        return active.current_snapshot()

    def advance_run(
        self,
        run_id: str,
        steps: int = 1,
    ) -> SimulationRunResult:
        if steps < 1:
            code = "invalid_steps"
            raise DomainValidationError(code)
        active = self._runs.get(run_id)
        if active is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        if active.state != "running":
            code = "run_state_conflict"
            raise EntityConflictError(code)

        active.current_clock_index = min(
            active.current_clock_index + steps,
            len(active.full_result.clocks) - 1,
        )
        if active.current_clock_index >= len(active.full_result.clocks) - 1:
            active.state = "completed"
        return active.current_snapshot()

    def stop_run(self, stop: SimulationStop) -> SimulationRunResult:
        active = self._runs.get(stop.run_id)
        if active is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        if active.state == "completed":
            code = "run_state_conflict"
            raise EntityConflictError(code)
        if active.state == "stopped":
            return active.current_snapshot()
        active.state = "stopped"
        return active.current_snapshot()

    def get_run(self, run_id: str) -> SimulationRunResult:
        active = self._runs.get(run_id)
        if active is None:
            code = "run_not_found"
            raise EntityNotFoundError(code)
        return active.current_snapshot()

    def get_trip_points(
        self,
        run_id: str,
        run_trip_id: str,
    ) -> tuple[GpsPoint, ...]:
        snapshot = self.get_run(run_id)
        for trip in snapshot.trips:
            if trip.execution.run_trip_id == run_trip_id:
                return trip.gps_points
        code = "run_trip_not_found"
        raise EntityNotFoundError(code)

    def get_trip_ground_truth(
        self,
        run_id: str,
        run_trip_id: str,
    ) -> GroundTruth:
        snapshot = self.get_run(run_id)
        for trip in snapshot.trips:
            if trip.execution.run_trip_id == run_trip_id:
                return trip.ground_truth
        code = "run_trip_not_found"
        raise EntityNotFoundError(code)

    def get_event_stream(
        self,
        run_id: str,
    ) -> tuple[SimulationStreamEvent, ...]:
        snapshot = self.get_run(run_id)
        return build_simulation_event_stream(snapshot)
