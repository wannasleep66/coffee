from collections.abc import AsyncIterator, Iterable, Iterator
from contextlib import asynccontextmanager
from dataclasses import replace
from itertools import count

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import open_session
from app.modules.realtime.events import (
    EpisodeUpdated,
    EpisodeUpdatedPayload,
    GpsPointRecorded,
    GpsPointRecordedPayload,
    RealtimeEpisode,
    RealtimeEvent,
    RealtimeVisit,
    RunUpdated,
    RunUpdatedPayload,
    TripUpdated,
    TripUpdatedPayload,
    VisitUpdated,
    VisitUpdatedPayload,
)
from app.modules.runs.live import simulation_episodes
from app.modules.runs.live_outbox import LiveOutboxPublisher
from app.modules.runs.outbox_repository import OutboxRepository
from app.modules.runs.repository import RunRepository
from app.modules.runs.simulation import GpsPoint, SimulationRun, SimulationTrip
from app.modules.runs.simulation_repository import SimulationRepository


def _events(
    run: SimulationRun, previous: SimulationRun, points: Iterable[GpsPoint]
) -> Iterator[RealtimeEvent]:
    revisions = count(previous.revision + 1)
    for point in points:
        observation = point.observation
        yield GpsPointRecorded(
            type="gps_point",
            payload=GpsPointRecordedPayload(
                run_id=run.run_id,
                run_trip_id=point.run_trip_id,
                bus_id=point.bus_id,
                seq=point.seq,
                observed_at=observation.observed_at,
                coordinates=observation.coordinates,
                speed_mps=observation.speed_mps,
                heading_deg=observation.heading_deg,
                revision=next(revisions),
            ),
        )
    old_trips = {trip.assignment.run_trip_id: trip for trip in previous.trips}
    for trip in run.trips:
        old = old_trips.get(trip.assignment.run_trip_id)
        if trip == old:
            continue
        yield from _trip_events(run.run_id, trip, old, revisions)
    if run.state != previous.state or run.recorded_to != previous.recorded_to:
        yield RunUpdated(
            type="run_updated",
            payload=RunUpdatedPayload(
                run_id=run.run_id,
                revision=next(revisions),
                state=run.state,
                simulation_at=run.simulation_at,
            ),
        )


def _trip_events(
    run_id: str,
    trip: SimulationTrip,
    old: SimulationTrip | None,
    revisions: Iterator[int],
) -> Iterator[RealtimeEvent]:
    trip_id = trip.assignment.run_trip_id
    previous_episodes = {
        episode.event_id: episode
        for episode in (simulation_episodes(old) if old is not None else ())
    }
    for episode in simulation_episodes(trip):
        if episode != previous_episodes.get(episode.event_id):
            yield EpisodeUpdated(
                type="episode_updated",
                payload=EpisodeUpdatedPayload(
                    run_id=run_id,
                    run_trip_id=trip_id,
                    revision=next(revisions),
                    episode=RealtimeEpisode.model_validate(
                        episode, from_attributes=True
                    ),
                ),
            )
    if trip.results is not None:
        previous_visits = (
            {visit.visit_id: visit for visit in old.results.stops.visits}
            if old is not None and old.results is not None
            else {}
        )
        for visit in trip.results.stops.visits:
            if visit != previous_visits.get(visit.visit_id):
                yield VisitUpdated(
                    type="visit_updated",
                    payload=VisitUpdatedPayload(
                        run_id=run_id,
                        run_trip_id=trip_id,
                        revision=next(revisions),
                        visit=RealtimeVisit.model_validate(visit, from_attributes=True),
                    ),
                )
    if old is None or trip.state != old.state:
        yield TripUpdated(
            type="trip_updated",
            payload=TripUpdatedPayload(
                run_id=run_id,
                run_trip_id=trip_id,
                revision=next(revisions),
                state=trip.state,
            ),
        )


class SimulationWriteTransaction:
    def __init__(self, session: AsyncSession) -> None:
        self.repository = SimulationRepository(session)
        self.imports = RunRepository(session)
        self.outbox = OutboxRepository(session)
        self.has_publications = False

    async def save(
        self,
        run: SimulationRun,
        previous: SimulationRun,
        points: Iterable[GpsPoint] = (),
    ) -> SimulationRun:
        events = list(_events(run, previous, points))
        revised = replace(run, revision=previous.revision + len(events))
        await self.repository.save_state(revised, previous)
        self.outbox.enqueue(run.run_id, events)
        self.has_publications = bool(events)
        return revised


class SimulationWrites:
    def __init__(
        self, factory: async_sessionmaker[AsyncSession], publisher: LiveOutboxPublisher
    ) -> None:
        self.factory = factory
        self.publisher = publisher

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[SimulationWriteTransaction]:
        async with open_session(self.factory) as session:
            transaction = SimulationWriteTransaction(session)
            yield transaction
        if transaction.has_publications:
            self.publisher.wake()
