from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.modules.simulator.domain import (
    AssignedTrip,
    DetourScenarioEvent,
    EarlyScenarioEvent,
    GpsLossScenarioEvent,
    GpsNoiseScenarioEvent,
    GpsOutlierScenarioEvent,
    LateScenarioEvent,
    MotionConfig,
    ReferenceEventKind,
    ScenarioEvent,
    SimulationAssignment,
    SimulationStart,
    SimulationStop,
    TrafficScenarioEvent,
    TripState,
)
from app.modules.trip_plans.domain import (
    DetourPath,
    DirectionRoadNetwork,
    LineStringGeometry,
    PlannedStopVisit,
    ResolvedTripPlan,
    RoadNodePoint,
    RoadSegment,
    StopPoint,
)
from app.modules.trip_plans.schemas import (
    DetourPathSchema,
    DirectionRoadNetworkSchema,
    ResolvedTripPlanSchema,
)

type CoordinatesField = tuple[
    Annotated[float, Field(ge=-180, le=180)],
    Annotated[float, Field(ge=-90, le=90)],
]


class AssignedTripSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    bus_id: str
    trip_id: str
    route_id: str
    direction_id: str
    plan_version: str
    state: TripState


class MotionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gps_interval_s: float = Field(gt=0)
    max_speed_mps: float = Field(gt=0)
    acceleration_mps2: float = Field(gt=0)
    braking_mps2: float = Field(gt=0)
    dwell_s: float = Field(ge=0)
    speed_variation_mps: float = Field(ge=0)
    gps_jitter_m: float = Field(ge=0)


class TrafficScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["traffic"]
    offset_s: float = Field(ge=0)
    duration_s: float = Field(gt=0)
    speed_factor: float = Field(gt=0, lt=1)


class EarlyScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["early"]
    visit_id: str
    advance_s: float = Field(gt=0)


class LateScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["late"]
    visit_id: str
    delay_s: float = Field(gt=0)


class DetourScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["detour"]
    exit_node_id: int | None = None
    rejoin_node_id: int | None = None

    @model_validator(mode="after")
    def validate_node_pair(self) -> "DetourScenarioEventSchema":
        if (self.exit_node_id is None) != (self.rejoin_node_id is None):
            msg = "Both exit_node_id and rejoin_node_id must be provided together"
            raise ValueError(msg)
        return self


class GpsLossScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["gps_loss"]
    offset_s: float = Field(ge=0)
    duration_s: float = Field(gt=0)


class GpsNoiseScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["gps_noise"]
    offset_s: float = Field(ge=0)
    duration_s: float = Field(gt=0)
    max_offset_m: float = Field(gt=0)


class GpsOutlierScenarioEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    bus_id: str
    kind: Literal["gps_outlier"]
    offset_s: float = Field(ge=0)
    offset_m: float = Field(gt=0)


type ScenarioEventSchema = Annotated[
    TrafficScenarioEventSchema
    | EarlyScenarioEventSchema
    | LateScenarioEventSchema
    | DetourScenarioEventSchema
    | GpsLossScenarioEventSchema
    | GpsNoiseScenarioEventSchema
    | GpsOutlierScenarioEventSchema,
    Field(discriminator="kind"),
]


class SimulationAssignmentSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution: AssignedTripSchema
    plan: ResolvedTripPlanSchema
    network: DirectionRoadNetworkSchema
    detours: dict[str, DetourPathSchema]


class SimulationStartSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    assignments: list[SimulationAssignmentSchema]
    motion: MotionSchema
    scenario: list[ScenarioEventSchema]


class SimulationStopSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)


class SimulationClockSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    simulation_at: AwareDatetime


class TripStartedSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    run_trip_id: str = Field(min_length=1)
    actual_start: AwareDatetime


class GpsPointSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    bus_id: str
    seq: int = Field(ge=1)
    observed_at: AwareDatetime
    coordinates: CoordinatesField
    speed_mps: float = Field(ge=0)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)


class ActualPositionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    at: AwareDatetime
    coordinates: CoordinatesField


class ActualVisitSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visit_id: str
    actual_at: AwareDatetime | None


class ReferenceEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    coordinates: CoordinatesField
    visit_id: str | None


class GroundTruthSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    actual_start: AwareDatetime
    actual_end: AwareDatetime
    path: list[ActualPositionSchema]
    visits: list[ActualVisitSchema]
    events: list[ReferenceEventSchema]


class TripFinishedSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    run_trip_id: str
    finished_at: AwareDatetime
    last_seq: int = Field(ge=0)


class SimulatedTripExecutionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution: AssignedTripSchema
    started: TripStartedSchema
    gps_points: list[GpsPointSchema]
    ground_truth: GroundTruthSchema
    finished: TripFinishedSchema | None


class SimulationRunResultSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    state: Literal["running", "completed", "stopped"]
    clocks: list[SimulationClockSchema]
    trips: list[SimulatedTripExecutionSchema]


def to_domain_scenario_event(  # noqa: PLR0911
    schema: ScenarioEventSchema,
) -> ScenarioEvent:
    if isinstance(schema, TrafficScenarioEventSchema):
        return TrafficScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            offset_s=schema.offset_s,
            duration_s=schema.duration_s,
            speed_factor=schema.speed_factor,
        )
    if isinstance(schema, EarlyScenarioEventSchema):
        return EarlyScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            visit_id=schema.visit_id,
            advance_s=schema.advance_s,
        )
    if isinstance(schema, LateScenarioEventSchema):
        return LateScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            visit_id=schema.visit_id,
            delay_s=schema.delay_s,
        )
    if isinstance(schema, DetourScenarioEventSchema):
        return DetourScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            exit_node_id=schema.exit_node_id,
            rejoin_node_id=schema.rejoin_node_id,
        )
    if isinstance(schema, GpsLossScenarioEventSchema):
        return GpsLossScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            offset_s=schema.offset_s,
            duration_s=schema.duration_s,
        )
    if isinstance(schema, GpsNoiseScenarioEventSchema):
        return GpsNoiseScenarioEvent(
            scenario_id=schema.scenario_id,
            bus_id=schema.bus_id,
            offset_s=schema.offset_s,
            duration_s=schema.duration_s,
            max_offset_m=schema.max_offset_m,
        )
    return GpsOutlierScenarioEvent(
        scenario_id=schema.scenario_id,
        bus_id=schema.bus_id,
        offset_s=schema.offset_s,
        offset_m=schema.offset_m,
    )


def _to_domain_assignment(
    item: SimulationAssignmentSchema,
) -> SimulationAssignment:
    execution = AssignedTrip(
        run_id=item.execution.run_id,
        run_trip_id=item.execution.run_trip_id,
        bus_id=item.execution.bus_id,
        trip_id=item.execution.trip_id,
        route_id=item.execution.route_id,
        direction_id=item.execution.direction_id,
        plan_version=item.execution.plan_version,
        state=item.execution.state,
    )
    plan = ResolvedTripPlan(
        trip_id=item.plan.trip_id,
        route_id=item.plan.route_id,
        direction_id=item.plan.direction_id,
        plan_version=item.plan.plan_version,
        timezone=item.plan.timezone,
        departure_at=item.plan.departure_at,
        geometry=LineStringGeometry(coordinates=tuple(item.plan.geometry.coordinates)),
        stops=tuple(
            StopPoint(
                stop_id=s.stop_id,
                name=s.name,
                coordinates=s.coordinates,
            )
            for s in item.plan.stops
        ),
        visits=tuple(
            PlannedStopVisit(
                position=v.position,
                visit_id=v.visit_id,
                stop_id=v.stop_id,
                stop_name=v.stop_name,
                coordinates=v.coordinates,
                event=v.event,
                planned_at=v.planned_at,
                source=v.source,
            )
            for v in item.plan.visits
        ),
    )
    network = DirectionRoadNetwork(
        direction_id=item.network.direction_id,
        plan_version=item.network.plan_version,
        nodes=tuple(
            RoadNodePoint(node_id=n.node_id, coordinates=n.coordinates)
            for n in item.network.nodes
        ),
        edges=tuple(
            RoadSegment(
                edge_id=e.edge_id,
                direction_id=e.direction_id,
                way_id=e.way_id,
                from_node_id=e.from_node_id,
                to_node_id=e.to_node_id,
                highway=e.highway,
                geometry=LineStringGeometry(coordinates=tuple(e.geometry.coordinates)),
                on_plan=e.on_plan,
            )
            for e in item.network.edges
        ),
    )
    detours = {
        sc_id: DetourPath(
            direction_id=d.direction_id,
            plan_version=d.plan_version,
            exit_node_id=d.exit_node_id,
            rejoin_node_id=d.rejoin_node_id,
            bypassed_edge_ids=tuple(d.bypassed_edge_ids),
            detour_edge_ids=tuple(d.detour_edge_ids),
            full_edge_ids=tuple(d.full_edge_ids),
            detour_geometry=LineStringGeometry(
                coordinates=tuple(d.detour_geometry.coordinates)
            ),
            full_geometry=LineStringGeometry(
                coordinates=tuple(d.full_geometry.coordinates)
            ),
            detour_length_m=d.detour_length_m,
            full_length_m=d.full_length_m,
        )
        for sc_id, d in item.detours.items()
    }
    return SimulationAssignment(
        execution=execution,
        plan=plan,
        network=network,
        detours=detours,
    )


def to_domain_simulation_start(schema: SimulationStartSchema) -> SimulationStart:
    return SimulationStart(
        run_id=schema.run_id,
        assignments=tuple(_to_domain_assignment(a) for a in schema.assignments),
        motion=MotionConfig(
            gps_interval_s=schema.motion.gps_interval_s,
            max_speed_mps=schema.motion.max_speed_mps,
            acceleration_mps2=schema.motion.acceleration_mps2,
            braking_mps2=schema.motion.braking_mps2,
            dwell_s=schema.motion.dwell_s,
            speed_variation_mps=schema.motion.speed_variation_mps,
            gps_jitter_m=schema.motion.gps_jitter_m,
        ),
        scenario=tuple(to_domain_scenario_event(sc) for sc in schema.scenario),
    )


def to_domain_simulation_stop(schema: SimulationStopSchema) -> SimulationStop:
    return SimulationStop(run_id=schema.run_id)
