from typing import Annotated, Literal

from fastapi import FastAPI
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
)

from app.modules.runs.domain import (
    EndReason,
    ScheduleStatus,
    TripState,
    VisitStatus,
)
from app.modules.runs.simulation import RunState

type Revision = Annotated[int, Field(ge=1)]
type EventId = Annotated[str, StringConstraints(pattern=r"^[^\x00]+$")]
type EventCoordinates = tuple[
    Annotated[float, Field(strict=True, ge=-180, le=180)],
    Annotated[float, Field(strict=True, ge=-90, le=90)],
]
type NonNegative = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]


class GpsPointRecordedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    bus_id: str
    seq: Annotated[int, Field(ge=1)]
    observed_at: AwareDatetime
    coordinates: EventCoordinates
    speed_mps: NonNegative
    heading_deg: Annotated[float, Field(ge=0, lt=360)] | None
    revision: Revision


class RunUpdatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: EventId
    revision: Revision
    state: RunState
    simulation_at: AwareDatetime


class TripRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: EventId
    run_trip_id: EventId
    revision: Revision


class RealtimeEpisode(BaseModel):
    event_id: str
    from_visit_id: str
    to_visit_id: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    duration_s: NonNegative | None
    max_distance_m: NonNegative
    exit_coordinates: EventCoordinates
    return_coordinates: EventCoordinates | None
    end_reason: EndReason | None


class RealtimeVisit(BaseModel):
    visit_id: str
    stop_id: str
    planned_at: AwareDatetime
    status: VisitStatus
    observed_at: AwareDatetime | None
    delta_s: float | None
    schedule_status: ScheduleStatus | None


class EpisodeUpdatedPayload(TripRevision):
    episode: RealtimeEpisode


class VisitUpdatedPayload(TripRevision):
    visit: RealtimeVisit


class TripUpdatedPayload(TripRevision):
    state: TripState


class GpsPointRecorded(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["gps_point"]
    payload: GpsPointRecordedPayload


class RunUpdated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["run_updated"]
    payload: RunUpdatedPayload


class EpisodeUpdated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["episode_updated"]
    payload: EpisodeUpdatedPayload


class VisitUpdated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["visit_updated"]
    payload: VisitUpdatedPayload


class TripUpdated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["trip_updated"]
    payload: TripUpdatedPayload


type RealtimeEvent = Annotated[
    GpsPointRecorded | RunUpdated | EpisodeUpdated | VisitUpdated | TripUpdated,
    Field(discriminator="type"),
]


def add_event_schemas(app: FastAPI, *extra_models: type[BaseModel]) -> None:
    components = app.openapi().setdefault("components", {}).setdefault("schemas", {})
    schema = TypeAdapter(RealtimeEvent).json_schema(
        ref_template="#/components/schemas/{model}"
    )
    for name, definition in schema.pop("$defs").items():
        components.setdefault(name, definition)
    components["RealtimeEvent"] = schema
    for extra_model in extra_models:
        extra_schema = extra_model.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
        for name, definition in extra_schema.pop("$defs", {}).items():
            components.setdefault(name, definition)
        components.setdefault(extra_model.__name__, extra_schema)
