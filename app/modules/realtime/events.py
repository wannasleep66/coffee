from typing import Annotated, Literal

from fastapi import FastAPI
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter

from app.modules.runs.domain import TripState
from app.modules.runs.live_schemas import GpsPointSchema
from app.modules.runs.schemas import (
    EpisodeSchema,
    Id,
    RepeatSettingsSchema,
    RunRequestSchema,
    VisitResultSchema,
)
from app.modules.runs.simulation import RunState

type Revision = Annotated[int, Field(ge=1)]


class GpsPointRecordedPayload(GpsPointSchema):
    revision: Revision


class RunUpdatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id
    revision: Revision
    state: RunState
    simulation_at: AwareDatetime


class TripRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Id
    run_trip_id: Id
    revision: Revision


class EpisodeUpdatedPayload(TripRevision):
    episode: EpisodeSchema


class VisitUpdatedPayload(TripRevision):
    visit: VisitResultSchema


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


def add_event_schemas(app: FastAPI) -> None:
    components = app.openapi().setdefault("components", {}).setdefault("schemas", {})
    schema = TypeAdapter(RealtimeEvent).json_schema(
        ref_template="#/components/schemas/{model}"
    )
    for name, definition in schema.pop("$defs").items():
        components.setdefault(name, definition)
    components["RealtimeEvent"] = schema
    for extra_model in (RunRequestSchema, RepeatSettingsSchema):
        extra_schema = extra_model.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
        for name, definition in extra_schema.pop("$defs", {}).items():
            components.setdefault(name, definition)
        components.setdefault(extra_model.__name__, extra_schema)
