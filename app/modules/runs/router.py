import json
from typing import Annotated

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    Request,
    Response,
    status,
)
from fastapi.exceptions import RequestValidationError
from pydantic import TypeAdapter, ValidationError

from app.core.schemas import ErrorSchema
from app.core.worker import SimulationWorker
from app.modules.runs.di import RunWriteServices, run_write_services
from app.modules.runs.domain import ImportedRun, RecordedAssignment
from app.modules.runs.live import LiveRunService
from app.modules.runs.live_schemas import (
    DashboardSchema,
    DetectedEventSchema,
    GpsPointSchema,
    LiveBusSchema,
    LiveSchema,
    OpenEpisodeSchema,
)
from app.modules.runs.schemas import (
    AssignedTripSchema,
    ChartSchema,
    DecisionSchema,
    DistanceSampleSchema,
    EpisodeSchema,
    FormValidationErrorSchema,
    Id,
    ImportForm,
    RecordedAssignmentSchema,
    ReportSchema,
    RulesSchema,
    RunCreatedSchema,
    RunDetailSchema,
    RunRequestSchema,
    StopPassageSchema,
    StopResultSchema,
    StopRunSchema,
    VisitResultSchema,
    parse_import,
)
from app.modules.runs.service import RunService
from app.modules.runs.simulation import (
    SimulationRun,
    SimulationSettings,
    SimulationTrip,
)
from app.modules.runs.simulation_service import SimulationService
from app.modules.runs.worker import SimulationRecorder
from app.modules.trip_plans.schemas import ResolvedTripPlanSchema

router = APIRouter(prefix="/api/runs")
_settings = TypeAdapter(SimulationSettings)
RunWriteDep = Annotated[RunWriteServices, Depends(run_write_services, scope="function")]


def _body_validation_error(exc: ValidationError) -> RequestValidationError:
    return RequestValidationError(
        [
            {**issue, "loc": ("body", *issue["loc"])}
            for issue in exc.errors(include_context=False, include_input=False)
        ]
    )


def _assignment(run: ImportedRun) -> AssignedTripSchema:
    plan = run.recording.plan
    return AssignedTripSchema(
        run_id=run.run_id,
        run_trip_id=run.run_trip_id,
        bus_id=run.recording.track.bus_id,
        trip_id=plan.trip_id,
        route_id=plan.route_id,
        direction_id=plan.direction_id,
        plan_version=plan.plan_version,
        state="completed",
    )


def _recorded_assignment(assignment: RecordedAssignment) -> RecordedAssignmentSchema:
    plan = assignment.plan
    return RecordedAssignmentSchema(
        run_id=assignment.run_id,
        run_trip_id=assignment.run_trip_id,
        bus_id=assignment.bus_id,
        trip_id=plan.trip_id,
        route_id=plan.route_id,
        direction_id=plan.direction_id,
        plan_version=plan.plan_version,
    )


def _simulation_assignment(
    run: SimulationRun, trip: SimulationTrip
) -> AssignedTripSchema:
    plan = trip.assignment.plan
    return AssignedTripSchema(
        run_id=run.run_id,
        run_trip_id=trip.assignment.run_trip_id,
        bus_id=trip.assignment.bus_id,
        trip_id=plan.trip_id,
        route_id=plan.route_id,
        direction_id=plan.direction_id,
        plan_version=plan.plan_version,
        state=trip.state,
    )


def _simulation_detail(run: SimulationRun) -> RunDetailSchema:
    return RunDetailSchema(
        run_id=run.run_id,
        source="simulation",
        state=run.state,
        assignments=[_simulation_assignment(run, trip) for trip in run.trips],
        created_at=run.created_at,
        route_ids=list(
            dict.fromkeys(trip.assignment.plan.route_id for trip in run.trips)
        ),
        bus_count=len(run.trips),
        rules=RulesSchema.model_validate(run.settings.rules, from_attributes=True),
        settings=RunRequestSchema.model_validate(
            _settings.dump_python(run.settings, mode="json", exclude_none=True)
        ),
        recorded_from=run.recorded_from,
        recorded_to=run.recorded_to,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {
            "description": "Simulation accepted or GPS import completed.",
            "headers": {
                "Location": {
                    "required": True,
                    "schema": {"type": "string", "format": "uri-reference"},
                }
            },
        },
        404: {"model": ErrorSchema},
        409: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/RunRequestSchema"},
                },
                "multipart/form-data": {
                    "schema": ImportForm.model_json_schema(),
                    "encoding": {
                        "rules": {"contentType": "application/json"},
                        "file": {"contentType": "application/json"},
                    },
                },
            },
        }
    },
)
async def start_run(
    request: Request,
    response: Response,
    background: BackgroundTasks,
    services: RunWriteDep,
    idempotency_key: Annotated[str | None, Header(min_length=1)] = None,
) -> RunCreatedSchema:
    is_multipart = (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        == "multipart/form-data"
    )
    if is_multipart:
        async with request.form() as form:
            try:
                track = await parse_import(ImportForm.model_validate(dict(form)))
            except ValidationError as exc:
                raise _body_validation_error(exc) from exc
        imported = await services.imports.import_track(track, idempotency_key)
        response.headers["Location"] = f"/api/runs/{imported.run_id}"
        return RunCreatedSchema(
            run_id=imported.run_id,
            state="completed",
            assignments=[_assignment(imported)],
        )

    try:
        body = await request.json()
        settings = _settings.validate_python(
            RunRequestSchema.model_validate(body).model_dump()
        )
    except ValidationError as exc:
        raise _body_validation_error(exc) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RequestValidationError(
            [{"type": "json_invalid", "loc": ("body",), "msg": "Invalid JSON"}]
        ) from exc
    run = await services.simulations.start(settings, idempotency_key)
    if run.state == "running":
        background.add_task(services.worker.start, run.run_id)
    response.headers["Location"] = f"/api/runs/{run.run_id}"
    return RunCreatedSchema(
        run_id=run.run_id,
        state="running",
        assignments=[
            _simulation_assignment(run, trip).model_copy(update={"state": "scheduled"})
            for trip in run.trips
        ],
    )


@router.get(
    "/{run_id}",
    responses={404: {"model": ErrorSchema}},
    response_model_exclude_unset=True,
)
@inject
async def get_run(
    run_id: str,
    service: FromDishka[RunService],
    simulations: FromDishka[SimulationService],
) -> RunDetailSchema:
    simulation = await simulations.find_run(run_id)
    if simulation is not None:
        return _simulation_detail(simulation)
    run = await service.get_run(run_id)
    track = run.recording.track
    start, end = track.bounds
    return RunDetailSchema(
        run_id=run.run_id,
        state="completed",
        source="import",
        assignments=[_assignment(run)],
        created_at=run.created_at,
        route_ids=[run.recording.plan.route_id],
        bus_count=1,
        rules=RulesSchema.model_validate(track.rules, from_attributes=True),
        settings=None,
        recorded_from=start,
        recorded_to=end,
    )


@router.patch(
    "/{run_id}",
    responses={404: {"model": ErrorSchema}, 409: {"model": ErrorSchema}},
    response_model_exclude_unset=True,
)
@inject
async def update_run(
    run_id: str,
    _body: StopRunSchema,
    background: BackgroundTasks,
    recorder: FromDishka[SimulationRecorder],
    worker: FromDishka[SimulationWorker],
) -> RunDetailSchema:
    run = await recorder.stop(run_id)
    background.add_task(worker.stop, run_id)
    return _simulation_detail(run)


@router.get(
    "/{run_id}/live",
    operation_id="getLive",
    responses={404: {"model": ErrorSchema}},
)
@inject
async def get_live(run_id: Id, service: FromDishka[LiveRunService]) -> LiveSchema:
    live = await service.get(run_id)
    summary = live.summary
    return LiveSchema(
        summary=DashboardSchema(
            run_id=run_id,
            state=summary.state,
            simulation_at=summary.simulation_at,
            buses_on_line=summary.buses_on_line,
            open_deviations=summary.open_deviations,
            passed=summary.passed,
            failed=summary.failed,
            recent_events=[
                DetectedEventSchema(
                    **_recorded_assignment(event.assignment).model_dump(),
                    event_id=event.event_id,
                    kind=event.kind,
                    started_at=event.started_at,
                    ended_at=event.ended_at,
                    coordinates=event.coordinates,
                    visit_id=event.visit_id,
                )
                for event in summary.recent_events
            ],
        ),
        buses=[
            LiveBusSchema(
                **_recorded_assignment(bus.assignment).model_dump(),
                state=bus.state,
                last_point=GpsPointSchema.from_point(run_id, bus.last_point)
                if bus.last_point is not None
                else None,
                connection=bus.connection,
            )
            for bus in live.buses
        ],
        open_episodes=[
            OpenEpisodeSchema(
                run_id=run_id,
                run_trip_id=item.run_trip_id,
                episode=EpisodeSchema.model_validate(
                    item.episode, from_attributes=True
                ),
            )
            for item in live.open_episodes
        ],
        revision=live.revision,
    )


@router.get(
    "/{run_id}/stops/{stop_id}/visits",
    responses={404: {"model": ErrorSchema}},
)
@inject
async def get_stop_visits(
    run_id: Id, stop_id: Id, service: FromDishka[RunService]
) -> list[StopPassageSchema]:
    passages = await service.list_stop_passages(run_id, stop_id)
    return [
        StopPassageSchema(
            **_recorded_assignment(passage.assignment).model_dump(),
            visit=VisitResultSchema.model_validate(passage.visit, from_attributes=True),
        )
        for passage in passages
    ]


@router.get(
    "/{run_id}/trips/{run_trip_id}/plan", responses={404: {"model": ErrorSchema}}
)
@inject
async def get_recorded_plan(
    run_id: str,
    run_trip_id: str,
    service: FromDishka[RunService],
) -> ResolvedTripPlanSchema:
    plan = await service.get_recorded_plan(run_id, run_trip_id)
    return ResolvedTripPlanSchema.model_validate(plan, from_attributes=True)


@router.get(
    "/{run_id}/trips/{run_trip_id}/report", responses={404: {"model": ErrorSchema}}
)
@inject
async def get_report(
    run_id: str,
    run_trip_id: str,
    service: FromDishka[RunService],
) -> ReportSchema:
    trip = await service.get_recorded_trip(run_id, run_trip_id)
    plan = trip.assignment.plan
    return ReportSchema(
        **_recorded_assignment(trip.assignment).model_dump(),
        state=trip.state,
        planned_start=plan.departure_at,
        planned_end=plan.visits[-1].planned_at if plan.visits else plan.departure_at,
        actual_start=trip.actual_start,
        actual_end=trip.actual_end,
        observed_from=trip.observed_from,
        observed_to=trip.observed_to,
        rules=RulesSchema.model_validate(trip.rules, from_attributes=True),
        stops=StopResultSchema.model_validate(trip.stops, from_attributes=True),
        episodes=[
            EpisodeSchema.model_validate(episode, from_attributes=True)
            for episode in trip.route.episodes
        ],
        decision=DecisionSchema.model_validate(trip.decision, from_attributes=True)
        if trip.decision is not None
        else None,
        reference_verdict=trip.reference_verdict,
    )


@router.get(
    "/{run_id}/trips/{run_trip_id}/series", responses={404: {"model": ErrorSchema}}
)
@inject
async def get_series(
    run_id: Id, run_trip_id: Id, service: FromDishka[RunService]
) -> ChartSchema:
    trip = await service.get_recorded_trip(run_id, run_trip_id)
    return ChartSchema(
        run_id=run_id,
        run_trip_id=run_trip_id,
        route_tolerance_m=trip.rules.route_tolerance_m,
        distances=[
            DistanceSampleSchema.model_validate(sample, from_attributes=True)
            for sample in trip.route.distances
        ],
        episodes=[
            EpisodeSchema.model_validate(episode, from_attributes=True)
            for episode in trip.route.episodes
        ],
        visits=[
            VisitResultSchema.model_validate(visit, from_attributes=True)
            for visit in trip.stops.visits
        ],
    )
