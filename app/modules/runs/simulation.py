from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from app.modules.runs.domain import (
    Decision,
    Episode,
    Observation,
    ReferenceEventKind,
    RouteResult,
    Rules,
    StopResult,
    TripState,
)
from app.modules.trip_plans.domain import (
    Coordinate,
    DetourPath,
    DirectionRoadNetwork,
    ResolvedTripPlan,
)

type RunState = Literal["running", "completed", "stopped", "failed"]
type StreamVersion = Literal[1, 2, 3]
CURRENT_STREAM_VERSION: StreamVersion = 3


@dataclass(frozen=True)
class Assignment:
    bus_id: str
    trip_id: str
    plan_version: str
    repeat_forever: bool = False


@dataclass(frozen=True)
class Motion:
    gps_interval_s: float
    max_speed_mps: float
    acceleration_mps2: float
    braking_mps2: float
    dwell_s: float
    speed_variation_mps: float
    gps_jitter_m: float


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    bus_id: str


@dataclass(frozen=True)
class IntervalScenario(Scenario):
    offset_s: float
    duration_s: float

    def active_at(self, elapsed_s: float) -> bool:
        return self.offset_s <= elapsed_s < self.offset_s + self.duration_s


@dataclass(frozen=True)
class Traffic(IntervalScenario):
    speed_factor: float
    kind: Literal["traffic"]


@dataclass(frozen=True)
class Early(Scenario):
    visit_id: str
    advance_s: float
    kind: Literal["early"]


@dataclass(frozen=True)
class Late(Scenario):
    visit_id: str
    delay_s: float
    kind: Literal["late"]


@dataclass(frozen=True)
class Detour(Scenario):
    kind: Literal["detour"]
    exit_node_id: int | None = None
    rejoin_node_id: int | None = None


@dataclass(frozen=True)
class GpsLoss(IntervalScenario):
    kind: Literal["gps_loss"]


@dataclass(frozen=True)
class GpsNoise(IntervalScenario):
    max_offset_m: float
    kind: Literal["gps_noise"]


@dataclass(frozen=True)
class GpsOutlier(Scenario):
    offset_s: float
    offset_m: float
    kind: Literal["gps_outlier"]


type ScenarioEvent = Traffic | Early | Late | Detour | GpsLoss | GpsNoise | GpsOutlier


@dataclass(frozen=True)
class SimulationSettings:
    assignments: tuple[Assignment, ...]
    motion: Motion
    rules: Rules
    scenario: tuple[ScenarioEvent, ...]
    random_events: bool | None = None


@dataclass(frozen=True)
class SimulationAssignment:
    run_trip_id: str
    bus_id: str
    plan: ResolvedTripPlan
    network: DirectionRoadNetwork
    detours: dict[str, DetourPath]
    repeat_forever: bool = False
    lap: int = 1

    def departure_at(self, scenario: tuple[ScenarioEvent, ...]) -> datetime:
        departure = self.plan.departure_at.astimezone(UTC)
        if not self.plan.visits:
            return departure
        first_visit_id = self.plan.visits[0].visit_id
        offset = sum(
            event.delay_s if isinstance(event, Late) else -event.advance_s
            for event in scenario
            if isinstance(event, (Early, Late))
            and event.bus_id == self.bus_id
            and event.visit_id == first_visit_id
        )
        return departure + timedelta(seconds=offset)


@dataclass(frozen=True)
class TripResults:
    route: RouteResult
    stops: StopResult
    processed_seq: int = 0
    decision: Decision | None = None
    reference: Decision | None = None
    reference_episodes: tuple[Episode, ...] = ()


@dataclass(frozen=True)
class SimulationTrip:
    assignment: SimulationAssignment
    state: TripState
    actual_start: datetime | None
    actual_end: datetime | None
    observed_from: datetime | None
    observed_to: datetime | None
    results: TripResults | None
    last_seq: int | None


@dataclass(frozen=True)
class SimulationRun:
    run_id: str
    state: RunState
    created_at: datetime
    settings: SimulationSettings
    trips: tuple[SimulationTrip, ...]
    recorded_from: datetime | None
    recorded_to: datetime | None
    revision: int = 0
    source_run_id: str | None = None
    stream_version: StreamVersion = CURRENT_STREAM_VERSION
    generated_scenario: tuple[ScenarioEvent, ...] = ()

    @property
    def scenario(self) -> tuple[ScenarioEvent, ...]:
        return self.settings.scenario + self.generated_scenario

    @property
    def simulation_at(self) -> datetime:
        return self.recorded_to or min(
            trip.assignment.departure_at(self.scenario) for trip in self.trips
        )


@dataclass(frozen=True)
class TripStarted:
    run_trip_id: str
    actual_start: datetime
    assignment: SimulationAssignment | None = None


@dataclass(frozen=True)
class ReferenceEvent:
    event_id: str
    scenario_id: str | None
    kind: ReferenceEventKind
    started_at: datetime
    ended_at: datetime | None
    coordinates: Coordinate
    visit_id: str | None = None


@dataclass(frozen=True)
class ReferenceSample:
    run_trip_id: str
    observation: Observation
    events: tuple[ReferenceEvent, ...]
    visit_ids: tuple[str, ...]


@dataclass(frozen=True)
class GpsPoint:
    run_trip_id: str
    bus_id: str
    seq: int
    observation: Observation


@dataclass(frozen=True)
class TripFinished:
    run_trip_id: str
    finished_at: datetime
    last_seq: int


type SimulationEvent = TripStarted | ReferenceSample | GpsPoint | TripFinished


@dataclass(frozen=True)
class SimulationTick:
    at: datetime
    events: tuple[SimulationEvent, ...]
