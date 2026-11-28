from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.modules.trip_plans.domain import (
    Coordinate,
    DetourPath,
    DirectionRoadNetwork,
    ResolvedTripPlan,
)

type TripState = Literal[
    "scheduled",
    "running",
    "completed",
    "interrupted",
    "failed",
]

type ScenarioKind = Literal[
    "traffic",
    "early",
    "late",
    "detour",
    "gps_loss",
    "gps_noise",
    "gps_outlier",
]

type ReferenceEventKind = Literal[
    "traffic",
    "early",
    "late",
    "detour",
    "gps_loss",
    "gps_noise",
    "gps_outlier",
    "missed_stop",
]


@dataclass(frozen=True)
class AssignedTrip:
    run_id: str
    run_trip_id: str
    bus_id: str
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str
    state: TripState


@dataclass(frozen=True)
class MotionConfig:
    gps_interval_s: float
    max_speed_mps: float
    acceleration_mps2: float
    braking_mps2: float
    dwell_s: float
    speed_variation_mps: float
    gps_jitter_m: float


@dataclass(frozen=True)
class TrafficScenarioEvent:
    scenario_id: str
    bus_id: str
    offset_s: float
    duration_s: float
    speed_factor: float
    kind: Literal["traffic"] = "traffic"


@dataclass(frozen=True)
class EarlyScenarioEvent:
    scenario_id: str
    bus_id: str
    visit_id: str
    advance_s: float
    kind: Literal["early"] = "early"


@dataclass(frozen=True)
class LateScenarioEvent:
    scenario_id: str
    bus_id: str
    visit_id: str
    delay_s: float
    kind: Literal["late"] = "late"


@dataclass(frozen=True)
class DetourScenarioEvent:
    scenario_id: str
    bus_id: str
    exit_node_id: int | None = None
    rejoin_node_id: int | None = None
    kind: Literal["detour"] = "detour"


@dataclass(frozen=True)
class GpsLossScenarioEvent:
    scenario_id: str
    bus_id: str
    offset_s: float
    duration_s: float
    kind: Literal["gps_loss"] = "gps_loss"


@dataclass(frozen=True)
class GpsNoiseScenarioEvent:
    scenario_id: str
    bus_id: str
    offset_s: float
    duration_s: float
    max_offset_m: float
    kind: Literal["gps_noise"] = "gps_noise"


@dataclass(frozen=True)
class GpsOutlierScenarioEvent:
    scenario_id: str
    bus_id: str
    offset_s: float
    offset_m: float
    kind: Literal["gps_outlier"] = "gps_outlier"


type ScenarioEvent = (
    TrafficScenarioEvent
    | EarlyScenarioEvent
    | LateScenarioEvent
    | DetourScenarioEvent
    | GpsLossScenarioEvent
    | GpsNoiseScenarioEvent
    | GpsOutlierScenarioEvent
)


@dataclass(frozen=True)
class SimulationAssignment:
    execution: AssignedTrip
    plan: ResolvedTripPlan
    network: DirectionRoadNetwork
    detours: dict[str, DetourPath]


@dataclass(frozen=True)
class SimulationStart:
    run_id: str
    assignments: tuple[SimulationAssignment, ...]
    motion: MotionConfig
    scenario: tuple[ScenarioEvent, ...]


@dataclass(frozen=True)
class SimulationStop:
    run_id: str


@dataclass(frozen=True)
class SimulationClock:
    run_id: str
    simulation_at: datetime


@dataclass(frozen=True)
class TripStarted:
    run_id: str
    run_trip_id: str
    actual_start: datetime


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


@dataclass(frozen=True)
class ActualPosition:
    at: datetime
    coordinates: Coordinate


@dataclass(frozen=True)
class ActualVisit:
    visit_id: str
    actual_at: datetime | None


@dataclass(frozen=True)
class ReferenceEvent:
    run_id: str
    run_trip_id: str
    bus_id: str
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str
    event_id: str
    scenario_id: str | None
    kind: ReferenceEventKind
    started_at: datetime
    ended_at: datetime | None
    coordinates: Coordinate
    visit_id: str | None


@dataclass(frozen=True)
class GroundTruth:
    run_id: str
    run_trip_id: str
    actual_start: datetime
    actual_end: datetime
    path: tuple[ActualPosition, ...]
    visits: tuple[ActualVisit, ...]
    events: tuple[ReferenceEvent, ...]


@dataclass(frozen=True)
class TripFinished:
    run_id: str
    run_trip_id: str
    finished_at: datetime
    last_seq: int


type SimulationStreamEvent = (
    SimulationClock | TripStarted | GpsPoint | GroundTruth | TripFinished
)


@dataclass(frozen=True)
class SimulatedTripExecution:
    execution: AssignedTrip
    started: TripStarted
    gps_points: tuple[GpsPoint, ...]
    ground_truth: GroundTruth
    finished: TripFinished | None


@dataclass(frozen=True)
class SimulationRunResult:
    run_id: str
    state: Literal["running", "completed", "stopped"]
    clocks: tuple[SimulationClock, ...]
    trips: tuple[SimulatedTripExecution, ...]
