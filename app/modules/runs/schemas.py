import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    WithJsonSchema,
    field_validator,
)

from app.core.errors import DomainValidationError
from app.modules.runs.domain import (
    EndReason,
    FailureRule,
    Observation,
    Outcome,
    Quality,
    Rules,
    ScheduleStatus,
    TrackImport,
    TripState,
    VisitStatus,
)
from app.modules.runs.simulation import RunState

Id = Annotated[str, StringConstraints(pattern=r"^[^\x00]+$")]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180)]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90)]
NonNegative = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
Positive = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
Fraction = Annotated[float, Field(strict=True, ge=0, le=1)]
Coordinates = tuple[Longitude, Latitude]
_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?"
    r"(?:[Zz]|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
)


class RulesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_tolerance_m: Positive
    stop_radius_m: Positive
    max_gps_gap_s: Positive
    early_tolerance_s: NonNegative
    late_tolerance_s: NonNegative
    min_confirmed_fraction: Fraction
    fail_on_deviation: StrictBool
    fail_on_schedule_violation: StrictBool
    match_tolerance_s: NonNegative


class AssignmentSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_id: Id
    trip_id: Id
    plan_version: Id


class MotionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gps_interval_s: Positive
    max_speed_mps: Positive
    acceleration_mps2: Positive
    braking_mps2: Positive
    dwell_s: NonNegative
    speed_variation_mps: NonNegative
    gps_jitter_m: NonNegative


class ScenarioSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: Id
    bus_id: Id


class IntervalScenarioSchema(ScenarioSchema):
    offset_s: NonNegative
    duration_s: Positive


class TrafficSchema(IntervalScenarioSchema):
    kind: Literal["traffic"]
    speed_factor: Annotated[float, Field(strict=True, gt=0, lt=1)]


class EarlySchema(ScenarioSchema):
    kind: Literal["early"]
    visit_id: Id
    advance_s: Positive


class LateSchema(ScenarioSchema):
    kind: Literal["late"]
    visit_id: Id
    delay_s: Positive


class DetourSchema(ScenarioSchema):
    kind: Literal["detour"]


class ExplicitDetourSchema(DetourSchema):
    exit_node_id: StrictInt
    rejoin_node_id: StrictInt


class GpsLossSchema(IntervalScenarioSchema):
    kind: Literal["gps_loss"]


class GpsNoiseSchema(IntervalScenarioSchema):
    kind: Literal["gps_noise"]
    max_offset_m: Positive


class GpsOutlierSchema(ScenarioSchema):
    kind: Literal["gps_outlier"]
    offset_s: NonNegative
    offset_m: Positive


ScenarioEventSchema = (
    TrafficSchema
    | EarlySchema
    | LateSchema
    | DetourSchema
    | ExplicitDetourSchema
    | GpsLossSchema
    | GpsNoiseSchema
    | GpsOutlierSchema
)


class RunRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignments: Annotated[list[AssignmentSchema], Field(min_length=1)]
    motion: MotionSchema
    rules: RulesSchema
    scenario: list[ScenarioEventSchema]


class StopRunSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["stopped"]


class ObservationSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    observed_at: Annotated[
        AwareDatetime,
        Field(description="Timestamp with at most microsecond precision."),
    ]
    coordinates: Coordinates
    speed_mps: NonNegative
    heading_deg: Annotated[float, Field(strict=True, ge=0, lt=360)] | None

    @field_validator("observed_at", mode="before")
    @classmethod
    def parse_observed_at(cls, value: object) -> datetime:
        if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
            msg = "Expected a timestamp with timezone and up to six fractional digits"
            raise ValueError(msg)
        return datetime.fromisoformat(value.upper())


_observations = TypeAdapter(Annotated[list[ObservationSchema], Field(min_length=1)])


class ImportForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_id: Id
    trip_id: Id
    plan_version: Id
    rules: Annotated[
        str | UploadFile,
        WithJsonSchema(RulesSchema.model_json_schema()),
    ]
    file: Annotated[
        UploadFile,
        Field(
            description=(
                "UTF-8 JSON array of observations in chronological order. "
                "Ties keep their file order."
            ),
            json_schema_extra={
                "format": "binary",
                "contentMediaType": "application/json",
                "contentSchema": {
                    "type": "array",
                    "minItems": 1,
                    "items": ObservationSchema.model_json_schema(),
                },
            },
        ),
    ]


async def parse_import(form: ImportForm) -> TrackImport:
    code = "invalid_track"
    contents = await form.file.read()
    try:
        points = _observations.validate_json(contents.decode("utf-8"))
        observations = tuple(
            Observation(
                point.observed_at.astimezone(UTC),
                point.coordinates,
                point.speed_mps,
                point.heading_deg,
            )
            for point in points
        )
    except (UnicodeDecodeError, ValidationError, OverflowError) as exc:
        raise DomainValidationError(code) from exc

    rules_json = form.rules if isinstance(form.rules, str) else await form.rules.read()
    try:
        rules = RulesSchema.model_validate_json(rules_json)
    except ValidationError as exc:
        errors = [
            {**issue, "loc": ("body", "rules", *issue["loc"])}
            for issue in exc.errors(include_context=False, include_input=False)
        ]
        raise RequestValidationError(errors) from exc
    return TrackImport(
        form.bus_id,
        form.trip_id,
        form.plan_version,
        Rules(**rules.model_dump()),
        observations,
    )


class FormValidationIssueSchema(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class FormValidationErrorSchema(BaseModel):
    detail: list[FormValidationIssueSchema]


class RecordedAssignmentSchema(BaseModel):
    run_id: str
    run_trip_id: str
    bus_id: str
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str


class AssignedTripSchema(RecordedAssignmentSchema):
    state: TripState


class RunCreatedSchema(BaseModel):
    run_id: str
    state: RunState
    assignments: list[AssignedTripSchema]


class RunDetailSchema(RunCreatedSchema):
    source: Literal["import", "simulation"]
    created_at: AwareDatetime
    route_ids: list[str]
    bus_count: int
    rules: RulesSchema
    settings: RunRequestSchema | None
    recorded_from: AwareDatetime | None
    recorded_to: AwareDatetime | None


class EpisodeSchema(BaseModel):
    event_id: str
    from_visit_id: str
    to_visit_id: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    duration_s: NonNegative | None
    max_distance_m: NonNegative
    exit_coordinates: Coordinates
    return_coordinates: Coordinates | None
    end_reason: EndReason | None


class VisitResultSchema(BaseModel):
    visit_id: str
    stop_id: str
    planned_at: AwareDatetime
    status: VisitStatus
    observed_at: AwareDatetime | None
    delta_s: float | None
    schedule_status: ScheduleStatus | None


class StopPassageSchema(RecordedAssignmentSchema):
    visit: VisitResultSchema


class DistanceSampleSchema(BaseModel):
    at: AwareDatetime
    coordinates: Coordinates | None
    distance_m: NonNegative | None
    quality: Quality


class ChartSchema(BaseModel):
    run_id: str
    run_trip_id: str
    route_tolerance_m: Positive
    distances: list[DistanceSampleSchema]
    episodes: list[EpisodeSchema]
    visits: list[VisitResultSchema]


class StopResultSchema(BaseModel):
    visits: list[VisitResultSchema]
    confirmed_count: int
    planned_count: int
    confirmed_fraction: Fraction


class ReasonSchema(BaseModel):
    rule: FailureRule
    required: float | bool
    actual: float | bool
    visit_ids: list[str]
    event_ids: list[str]


class DecisionSchema(BaseModel):
    verdict: Outcome
    reasons: list[ReasonSchema]


class ReportSchema(AssignedTripSchema):
    planned_start: AwareDatetime
    planned_end: AwareDatetime
    actual_start: AwareDatetime | None
    actual_end: AwareDatetime | None
    observed_from: AwareDatetime | None
    observed_to: AwareDatetime | None
    rules: RulesSchema
    stops: StopResultSchema
    episodes: list[EpisodeSchema]
    decision: DecisionSchema | None
    reference_verdict: Outcome | None
