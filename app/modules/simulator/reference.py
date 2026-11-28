from dataclasses import replace
from datetime import datetime, timedelta

from app.modules.runs.domain import Observation
from app.modules.runs.simulation import (
    Detour,
    Early,
    GpsOutlier,
    IntervalScenario,
    Late,
    ReferenceEvent,
    ScenarioEvent,
)
from app.modules.trip_plans.domain import Coordinate


class ReferenceEvents:
    def __init__(
        self,
        run_trip_id: str,
        scenario: tuple[ScenarioEvent, ...],
        detours: dict[str, tuple[float, float]],
        missed_visits: dict[str, float],
    ) -> None:
        self.run_trip_id = run_trip_id
        self.scenario = scenario
        self.detours = detours
        self.missed_visits = missed_visits
        self.recorded: dict[str, ReferenceEvent] = {}
        self.previous: tuple[Observation, float] | None = None

    def record(
        self,
        started_at: datetime,
        actual: Observation,
        distance_m: float,
        occurred: tuple[str, ...],
        *,
        finished: bool,
    ) -> tuple[ReferenceEvent, ...]:
        updates: list[ReferenceEvent] = []
        for event in self.scenario:
            if (
                isinstance(event, (Early, Late, GpsOutlier))
                and event.scenario_id not in occurred
            ):
                continue
            current = self._scenario_event(
                event, actual, distance_m, started_at=started_at, finished=finished
            )
            if current is None:
                continue
            previous = self.recorded.get(current.event_id)
            if previous is None or (
                previous.ended_at is None and current.ended_at is not None
            ):
                if previous is not None:
                    current = replace(previous, ended_at=current.ended_at)
                updates.append(current)
                self.recorded[current.event_id] = current

        for visit_id, progress in self.missed_visits.items():
            event_id = f"{self.run_trip_id}:missed:{visit_id}"
            if distance_m >= progress and event_id not in self.recorded:
                at, coordinates = self._position_at(actual, distance_m, progress)
                missed = ReferenceEvent(
                    event_id, None, "missed_stop", at, None, coordinates, visit_id
                )
                updates.append(missed)
                self.recorded[event_id] = missed
        self.previous = actual, distance_m
        return tuple(updates)

    def _scenario_event(
        self,
        event: ScenarioEvent,
        actual: Observation,
        distance_m: float,
        *,
        started_at: datetime,
        finished: bool,
    ) -> ReferenceEvent | None:
        end = None
        if isinstance(event, IntervalScenario):
            elapsed = (actual.observed_at - started_at).total_seconds()
            if elapsed < event.offset_s:
                return None
            start = started_at + timedelta(seconds=event.offset_s)
            end_offset = event.offset_s + event.duration_s
            if elapsed >= end_offset:
                end = started_at + timedelta(seconds=end_offset)
            elif finished:
                end = actual.observed_at
            coordinates = self._coordinates_at(actual, start)
        elif isinstance(event, Detour):
            entry, exit_ = self.detours[event.scenario_id]
            if distance_m < entry:
                return None
            start, coordinates = self._position_at(actual, distance_m, entry)
            if distance_m >= exit_:
                end = self._position_at(actual, distance_m, exit_)[0]
            elif finished:
                end = actual.observed_at
        else:
            start = actual.observed_at
            coordinates = actual.coordinates

        return ReferenceEvent(
            event_id=f"{self.run_trip_id}:scenario:{event.scenario_id}",
            scenario_id=event.scenario_id,
            kind=event.kind,
            started_at=start,
            ended_at=end,
            coordinates=coordinates,
            visit_id=event.visit_id if isinstance(event, (Early, Late)) else None,
        )

    def _coordinates_at(self, actual: Observation, at: datetime) -> Coordinate:
        if self.previous is None:
            return actual.coordinates
        previous, _ = self.previous
        elapsed = actual.observed_at - previous.observed_at
        if not elapsed:
            return actual.coordinates
        fraction = max(0, min(1, (at - previous.observed_at) / elapsed))
        lon, lat = previous.coordinates
        next_lon, next_lat = actual.coordinates
        delta_lon = (next_lon - lon + 180) % 360 - 180
        return (
            (lon + delta_lon * fraction + 180) % 360 - 180,
            lat + (next_lat - lat) * fraction,
        )

    def _position_at(
        self, actual: Observation, distance_m: float, target_m: float
    ) -> tuple[datetime, Coordinate]:
        if self.previous is None:
            return actual.observed_at, actual.coordinates
        previous, previous_m = self.previous
        if distance_m <= previous_m:
            return actual.observed_at, actual.coordinates
        fraction = max(0, min(1, (target_m - previous_m) / (distance_m - previous_m)))
        at = (
            previous.observed_at
            + (actual.observed_at - previous.observed_at) * fraction
        )
        return at, self._coordinates_at(actual, at)
