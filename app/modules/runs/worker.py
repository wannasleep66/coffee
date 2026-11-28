import asyncio
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from datetime import datetime
from itertools import takewhile

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import EntityConflictError, EntityNotFoundError
from app.db.session import open_session
from app.modules.route_deviations.control import analyse_route
from app.modules.runs.domain import Observation, RouteResult, Rules
from app.modules.runs.live_updates import SimulationWrites
from app.modules.runs.simulation import (
    GpsPoint,
    ReferenceSample,
    SimulationEvent,
    SimulationRun,
    SimulationTick,
    SimulationTrip,
    TripFinished,
    TripResults,
    TripStarted,
)
from app.modules.runs.simulation_repository import SimulationRepository
from app.modules.simulator.stream import Simulator
from app.modules.stop_control.control import (
    analyse_stops,
    analyse_stops_live,
)
from app.modules.trip_verdict.service import decide_trip, evaluate_reference

_BATCH_SIZE = 24
_PLAYBACK_RATE = 1


class SimulationSourceError(Exception):
    pass


async def _playback_batches(
    ticks: Iterator[SimulationTick], origin: datetime
) -> AsyncIterator[tuple[SimulationTick, ...]]:
    loop = asyncio.get_running_loop()
    started_at: float | None = None
    tick = next(ticks, None)
    while tick is not None:
        delay = (tick.at - origin).total_seconds() / _PLAYBACK_RATE
        # Recovery can replay the committed prefix before starting the clock.
        if started_at is None and delay >= 0:
            started_at = loop.time()
        if started_at is not None and delay > 0:
            await asyncio.sleep(max(0, started_at + delay - loop.time()))

        # Commit due ticks together without waiting for a future GPS measurement.
        elapsed = 0.0 if started_at is None else loop.time() - started_at
        batch = [tick]
        tick = next(ticks, None)
        while (
            tick is not None
            and len(batch) < _BATCH_SIZE
            and (tick.at - origin).total_seconds() <= elapsed * _PLAYBACK_RATE
        ):
            batch.append(tick)
            tick = next(ticks, None)
        yield tuple(batch)


async def _record_point(
    repository: SimulationRepository,
    trip: SimulationTrip,
    point: GpsPoint,
    new_points: list[GpsPoint],
) -> SimulationTrip:
    if (
        point.bus_id != trip.assignment.bus_id
        or point.seq < 1
        or (trip.last_seq is not None and point.seq > trip.last_seq)
    ):
        msg = f"Invalid GPS key for trip {point.run_trip_id}, seq {point.seq}"
        raise SimulationSourceError(msg)
    accepted, inserted = await repository.save_point(point)
    if accepted != point.observation:
        msg = f"Conflicting GPS content for trip {point.run_trip_id}, seq {point.seq}"
        raise SimulationSourceError(msg)
    if inserted:
        new_points.append(point)
    at = accepted.observed_at
    return replace(
        trip,
        observed_from=min(trip.observed_from or at, at),
        observed_to=max(trip.observed_to or at, at),
    )


def _finish_trip(trip: SimulationTrip, event: TripFinished) -> SimulationTrip:
    if event.last_seq < 0 or (
        trip.last_seq is not None
        and (event.last_seq != trip.last_seq or event.finished_at != trip.actual_end)
    ):
        msg = f"Invalid finish for trip {event.run_trip_id}"
        raise SimulationSourceError(msg)
    return replace(trip, actual_end=event.finished_at, last_seq=event.last_seq)


def _preserve_episode_ids(route: RouteResult, previous: RouteResult) -> RouteResult:
    # A longer prefix can extend an episode or record its return to the route.
    event_ids = {
        (episode.started_at, episode.exit_coordinates): episode.event_id
        for episode in previous.episodes
    }
    return replace(
        route,
        episodes=tuple(
            replace(
                episode,
                event_id=event_ids.get(
                    (episode.started_at, episode.exit_coordinates), episode.event_id
                ),
            )
            for episode in route.episodes
        ),
    )


async def _process_trip(
    repository: SimulationRepository,
    trip: SimulationTrip,
    rules: Rules,
    prefix: list[Observation],
) -> SimulationTrip:
    if trip.state == "completed":
        return trip
    run_trip_id = trip.assignment.run_trip_id
    sequenced = await repository.read_points(run_trip_id, after_seq=len(prefix))
    highest_seq = sequenced[-1][0] if sequenced else len(prefix)
    if trip.last_seq is not None and highest_seq > trip.last_seq:
        msg = f"GPS points follow the final seq for trip {run_trip_id}"
        raise SimulationSourceError(msg)
    prefix.extend(
        point
        for _, (_, point) in takewhile(
            lambda item: item[0] == item[1][0],
            enumerate(sequenced, start=len(prefix) + 1),
        )
    )
    processed_seq = len(prefix)
    complete = trip.actual_start is not None and processed_seq == trip.last_seq
    if (
        not complete
        and trip.results is not None
        and trip.results.processed_seq == processed_seq
    ):
        return trip

    points = tuple(prefix)
    plan = trip.assignment.plan
    route = analyse_route(plan, points, rules)
    if trip.results is not None and trip.results.route.episodes:
        route = _preserve_episode_ids(route, trip.results.route)
    if not complete:
        stops = analyse_stops_live(plan, points, rules)
        return replace(trip, results=TripResults(route, stops, processed_seq))
    stops = analyse_stops(plan, points, rules)
    reference = await repository.read_reference(run_trip_id)
    visits = {
        visit_id: sample.observation.observed_at
        for sample in reference
        for visit_id in sample.visit_ids
    }
    reference_decision, reference_episodes = evaluate_reference(
        plan, rules, tuple(sample.observation for sample in reference), visits
    )
    return replace(
        trip,
        state="completed",
        results=TripResults(
            route,
            stops,
            processed_seq,
            decide_trip(rules, route, stops),
            reference_decision,
            reference_episodes,
        ),
    )


async def _trip_for_event(
    repository: SimulationRepository,
    run_id: str,
    trips: dict[str, SimulationTrip],
    event: SimulationEvent,
) -> SimulationTrip:
    trip = trips.get(event.run_trip_id)
    if trip is not None:
        return trip
    if not isinstance(event, TripStarted) or event.assignment is None:
        msg = f"Unknown execution {event.run_trip_id}"
        raise SimulationSourceError(msg)
    return await repository.add_trip(run_id, event.assignment)


async def _record_batch(
    repository: SimulationRepository,
    run: SimulationRun,
    ticks: tuple[SimulationTick, ...],
    prefixes: dict[str, list[Observation]],
) -> tuple[SimulationRun, list[GpsPoint]]:
    trips = {trip.assignment.run_trip_id: trip for trip in run.trips}
    reference: list[ReferenceSample] = []
    new_points: list[GpsPoint] = []
    needs_processing: set[str] = set()
    for tick in ticks:
        for event in tick.events:
            trip = await _trip_for_event(repository, run.run_id, trips, event)
            match event:
                case TripStarted():
                    if trip.actual_start is None:
                        trip = replace(
                            trip, actual_start=event.actual_start, state="running"
                        )
                        needs_processing.add(event.run_trip_id)
                case GpsPoint():
                    trip = await _record_point(repository, trip, event, new_points)
                    needs_processing.add(event.run_trip_id)
                case ReferenceSample():
                    reference.append(event)
                case TripFinished():
                    trip = _finish_trip(trip, event)
                    needs_processing.add(event.run_trip_id)
            trips[event.run_trip_id] = trip
    await repository.save_reference_samples(reference)
    for run_trip_id in needs_processing:
        trip = await _process_trip(
            repository,
            trips[run_trip_id],
            run.settings.rules,
            prefixes.setdefault(run_trip_id, []),
        )
        trips[run_trip_id] = trip
        if trip.state == "completed":
            prefixes.pop(run_trip_id, None)
    clock = max(tick.at for tick in ticks)
    recorded = replace(
        run,
        trips=tuple(trips.values()),
        recorded_from=run.recorded_from or ticks[0].at,
        recorded_to=max(run.recorded_to or clock, clock),
    )
    return recorded, new_points


class SimulationRecorder:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        simulator: Simulator,
        updates: SimulationWrites,
    ) -> None:
        self.factory = factory
        self.simulator = simulator
        self.updates = updates

    async def running_ids(self) -> list[str]:
        async with open_session(self.factory) as session:
            return await SimulationRepository(session).running_ids()

    async def record(self, run_id: str) -> None:
        async with open_session(self.factory) as session:
            run = await SimulationRepository(session).find_run(run_id)
        if run is None or run.state != "running":
            return
        prefixes: dict[str, list[Observation]] = {}
        async for ticks in _playback_batches(
            self.simulator.ticks(run), run.simulation_at
        ):
            async with self.updates.transaction() as update:
                repository = update.repository
                previous = await repository.find_run(run_id, for_update=True)
                if previous is None or previous.state != "running":
                    return
                run, points = await _record_batch(repository, previous, ticks, prefixes)
                await update.save(run, previous, points)
        async with self.updates.transaction() as update:
            run = await update.repository.find_run(run_id, for_update=True)
            if run is None or run.state != "running":
                return
            if any(trip.state != "completed" for trip in run.trips):
                msg = f"Simulation {run_id} ended before all executions completed"
                raise SimulationSourceError(msg)
            await update.save(replace(run, state="completed"), run)

    async def fail(self, run_id: str) -> None:
        async with self.updates.transaction() as update:
            run = await update.repository.find_run(run_id, for_update=True)
            if run is None or run.state != "running":
                return
            trips = tuple(
                replace(trip, state="failed") if trip.state != "completed" else trip
                for trip in run.trips
            )
            await update.save(replace(run, state="failed", trips=trips), run)

    async def stop(self, run_id: str) -> SimulationRun:
        async with self.updates.transaction() as update:
            repository = update.repository
            run = await repository.find_run(run_id, for_update=True)
            if run is None:
                if await update.imports.find_run(run_id) is None:
                    code = "run_not_found"
                    raise EntityNotFoundError(code)
                code = "run_state_conflict"
                raise EntityConflictError(code)
            if run.state == "stopped":
                return run
            if run.state != "running":
                code = "run_state_conflict"
                raise EntityConflictError(code)
            trips = tuple(
                replace(
                    trip,
                    state="interrupted",
                    actual_end=trip.actual_end or run.recorded_to
                    if trip.actual_start is not None
                    else None,
                )
                if trip.state in {"scheduled", "running"}
                else trip
                for trip in run.trips
            )
            return await update.save(replace(run, state="stopped", trips=trips), run)
