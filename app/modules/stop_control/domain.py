from dataclasses import dataclass
from datetime import datetime

from app.modules.runs.domain import (
    Observation,
    Rules,
    ScheduleStatus,
    StopResult,
    VisitResult,
    VisitStatus,
)
from app.modules.trip_plans.domain import Coordinate, PlannedStopVisit, ResolvedTripPlan


@dataclass(frozen=True)
class ControlStart:
    run_id: str
    run_trip_id: str
    plan: ResolvedTripPlan
    rules: Rules


@dataclass(frozen=True)
class GpsPoint:
    run_id: str
    run_trip_id: str
    bus_id: str
    seq: int
    observed_at: datetime
    coordinates: Coordinate
    speed_mps: float
    heading_deg: float | None

    def to_observation(self) -> Observation:
        return Observation(
            observed_at=self.observed_at,
            coordinates=self.coordinates,
            speed_mps=self.speed_mps,
            heading_deg=self.heading_deg,
        )


@dataclass(frozen=True)
class TripFinished:
    run_id: str
    run_trip_id: str
    finished_at: datetime
    last_seq: int


@dataclass(frozen=True)
class VisitUpdate:
    run_id: str
    run_trip_id: str
    visit: VisitResult


@dataclass(frozen=True)
class StopControlFinished:
    run_id: str
    run_trip_id: str
    stops: StopResult

    @classmethod
    def from_stop_result(
        cls,
        run_id: str,
        run_trip_id: str,
        stops: StopResult,
    ) -> "StopControlFinished":
        return cls(
            run_id=run_id,
            run_trip_id=run_trip_id,
            stops=stops,
        )


__all__ = [
    "ControlStart",
    "GpsPoint",
    "Observation",
    "PlannedStopVisit",
    "ResolvedTripPlan",
    "Rules",
    "ScheduleStatus",
    "StopControlFinished",
    "StopResult",
    "TripFinished",
    "VisitResult",
    "VisitStatus",
    "VisitUpdate",
]
