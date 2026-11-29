from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.runs.domain import EventKind
from app.modules.runs.live import Connection
from app.modules.runs.schemas import (
    AssignedTripSchema,
    Coordinates,
    EpisodeSchema,
    NonNegative,
    RecordedAssignmentSchema,
)
from app.modules.runs.simulation import GpsPoint, RunState
from app.modules.trip_plans.schemas import LineStringGeometrySchema


class GpsPointSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    bus_id: str
    seq: Annotated[int, Field(ge=1)]
    observed_at: AwareDatetime
    coordinates: Coordinates
    speed_mps: NonNegative
    heading_deg: Annotated[float, Field(ge=0, lt=360)] | None

    @classmethod
    def from_point(cls, run_id: str, point: GpsPoint) -> Self:
        observation = point.observation
        return cls(
            run_id=run_id,
            run_trip_id=point.run_trip_id,
            bus_id=point.bus_id,
            seq=point.seq,
            observed_at=observation.observed_at,
            coordinates=observation.coordinates,
            speed_mps=observation.speed_mps,
            heading_deg=observation.heading_deg,
        )


class LiveBusSchema(AssignedTripSchema):
    model_config = ConfigDict(extra="forbid")

    last_point: GpsPointSchema | None
    connection: Connection


class DetectedEventSchema(RecordedAssignmentSchema):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    kind: EventKind
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    coordinates: Coordinates | None
    visit_id: str | None


class OpenEpisodeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    episode: EpisodeSchema


class DashboardSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    state: RunState
    simulation_at: AwareDatetime
    buses_on_line: Annotated[int, Field(ge=0)]
    open_deviations: Annotated[int, Field(ge=0)]
    passed: Annotated[int, Field(ge=0)]
    failed: Annotated[int, Field(ge=0)]
    recent_events: list[DetectedEventSchema]


class LiveSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: DashboardSchema
    buses: list[LiveBusSchema]
    open_episodes: list[OpenEpisodeSchema]
    revision: Annotated[int, Field(ge=0)]


class PublicEventSchema(BaseModel):
    kind: EventKind
    bus_id: str
    route_id: str
    started_at: AwareDatetime


class PublicBusSchema(BaseModel):
    bus_id: str
    coordinates: Coordinates
    connection: Connection


class PublicSummarySchema(BaseModel):
    simulation_at: AwareDatetime
    buses_on_line: int
    bus_count: int
    open_deviations: int
    passed: int
    failed: int
    recent_events: list[PublicEventSchema]
    route_lines: list[LineStringGeometrySchema]
    buses: list[PublicBusSchema]
