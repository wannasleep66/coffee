from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.modules.trip_plans.domain import Coordinate, ResolvedTripPlan

type VisitStatus = Literal["pending", "confirmed", "missed", "unconfirmed"]
type ScheduleStatus = Literal["early", "on_time", "late"]
type Outcome = Literal["pass", "fail"]
type FailureRule = Literal[
    "min_confirmed_fraction", "fail_on_deviation", "fail_on_schedule_violation"
]
type EndReason = Literal["returned", "trip_ended"]
type Quality = Literal["observed", "estimated", "unconfirmed"]
type TripState = Literal["scheduled", "running", "completed", "interrupted", "failed"]


@dataclass(frozen=True)
class Observation:
    observed_at: datetime
    coordinates: Coordinate
    speed_mps: float
    heading_deg: float | None


@dataclass(frozen=True)
class Rules:
    route_tolerance_m: float
    stop_radius_m: float
    max_gps_gap_s: float
    early_tolerance_s: float
    late_tolerance_s: float
    min_confirmed_fraction: float
    fail_on_deviation: bool
    fail_on_schedule_violation: bool
    match_tolerance_s: float


@dataclass(frozen=True)
class TrackImport:
    bus_id: str
    trip_id: str
    plan_version: str
    rules: Rules
    observations: tuple[Observation, ...]

    @property
    def bounds(self) -> tuple[datetime, datetime]:
        return self.observations[0].observed_at, self.observations[-1].observed_at


@dataclass(frozen=True)
class DistanceSample:
    at: datetime
    coordinates: Coordinate | None
    distance_m: float | None
    quality: Quality


@dataclass(frozen=True)
class Episode:
    event_id: str
    from_visit_id: str
    to_visit_id: str
    started_at: datetime
    ended_at: datetime | None
    duration_s: float | None
    max_distance_m: float
    exit_coordinates: Coordinate
    return_coordinates: Coordinate | None
    end_reason: EndReason | None


@dataclass(frozen=True)
class RouteResult:
    distances: tuple[DistanceSample, ...]
    episodes: tuple[Episode, ...]


@dataclass(frozen=True)
class VisitResult:
    visit_id: str
    stop_id: str
    planned_at: datetime
    status: VisitStatus
    observed_at: datetime | None = None
    delta_s: float | None = None
    schedule_status: ScheduleStatus | None = None


@dataclass(frozen=True)
class StopResult:
    visits: tuple[VisitResult, ...]
    confirmed_count: int
    planned_count: int
    confirmed_fraction: float


@dataclass(frozen=True)
class Reason:
    rule: FailureRule
    required: float | bool
    actual: float | bool
    visit_ids: tuple[str, ...] = ()
    event_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Decision:
    verdict: Outcome
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class Recording:
    plan: ResolvedTripPlan
    track: TrackImport
    route: RouteResult
    stops: StopResult
    decision: Decision


@dataclass(frozen=True)
class ImportedRun:
    run_id: str
    run_trip_id: str
    created_at: datetime
    recording: Recording


@dataclass(frozen=True)
class RecordedAssignment:
    run_id: str
    run_trip_id: str
    bus_id: str
    plan: ResolvedTripPlan


@dataclass(frozen=True)
class RecordedTrip:
    assignment: RecordedAssignment
    state: TripState
    rules: Rules
    route: RouteResult
    stops: StopResult
    actual_start: datetime | None
    actual_end: datetime | None
    observed_from: datetime | None
    observed_to: datetime | None
    decision: Decision | None
    reference_verdict: Outcome | None


@dataclass(frozen=True)
class StopPassage:
    assignment: RecordedAssignment
    visit: VisitResult
