from dataclasses import dataclass
from datetime import datetime

from app.modules.runs.domain import (
    DistanceSample,
    EndReason,
    Episode,
    Gap,
    Observation,
    Quality,
    RouteResult,
    Rules,
)
from app.modules.trip_plans.domain import Coordinate, ResolvedTripPlan

type RouteChange = Episode | Gap | DistanceSample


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
class RouteUpdate:
    run_id: str
    run_trip_id: str
    change: RouteChange


@dataclass(frozen=True)
class RouteControlResult:
    run_id: str
    run_trip_id: str
    distances: tuple[DistanceSample, ...]
    gaps: tuple[Gap, ...]
    episodes: tuple[Episode, ...]

    @classmethod
    def from_route_result(
        cls,
        run_id: str,
        run_trip_id: str,
        result: RouteResult,
    ) -> "RouteControlResult":
        return cls(
            run_id=run_id,
            run_trip_id=run_trip_id,
            distances=result.distances,
            gaps=result.gaps,
            episodes=result.episodes,
        )


__all__ = [
    "ControlStart",
    "DistanceSample",
    "EndReason",
    "Episode",
    "Gap",
    "GpsPoint",
    "Observation",
    "Quality",
    "RouteChange",
    "RouteControlResult",
    "RouteResult",
    "RouteUpdate",
    "Rules",
    "TripFinished",
]
