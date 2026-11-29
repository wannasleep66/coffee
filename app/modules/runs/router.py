import csv
import io
import json
from datetime import datetime
from typing import Annotated, Literal

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    Query,
    Request,
    Response,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, Field, TypeAdapter, ValidationError

from app.core.errors import NotAcceptableError
from app.core.schemas import ErrorSchema
from app.core.worker import SimulationWorker
from app.modules.runs.di import RunWriteServices, run_write_services
from app.modules.runs.domain import (
    Comparison,
    DetectedEvent,
    ExportGpsPoint,
    History,
    ImportedRun,
    RecordedAssignment,
    RecordedReferenceEvent,
    ScenarioKind,
    Source,
    TripHistory,
)
from app.modules.runs.filters import RunFilter
from app.modules.runs.live import LiveRunService
from app.modules.runs.live_schemas import (
    DashboardSchema,
    DetectedEventSchema,
    GpsPointSchema,
    LiveBusSchema,
    LiveSchema,
    OpenEpisodeSchema,
    PublicBusSchema,
    PublicEventSchema,
    PublicSummarySchema,
)
from app.modules.runs.schemas import (
    AnalyticsSchema,
    AnalyticsTripSchema,
    AssignedTripSchema,
    ChartSchema,
    ComparisonSchema,
    DecisionSchema,
    DetectedEventItemSchema,
    DistanceSampleSchema,
    EpisodeSchema,
    ExportGpsPointSchema,
    FormValidationErrorSchema,
    GapSchema,
    HistorySchema,
    Id,
    ImportForm,
    MatchSchema,
    RecordedAssignmentSchema,
    ReferenceEventSchema,
    RepeatSettingsSchema,
    ReportSchema,
    RulesSchema,
    RunCreatedSchema,
    RunDetailSchema,
    RunPageSchema,
    RunRequestSchema,
    RunSummarySchema,
    StopPassageSchema,
    StopResultSchema,
    StopRunSchema,
    TotalsSchema,
    TripHistoryPointSchema,
    TripHistorySchema,
    VisitResultSchema,
    parse_import,
)
from app.modules.runs.service import RunService
from app.modules.runs.simulation import (
    RunState,
    ScenarioEvent,
    SimulationRun,
    SimulationSettings,
    SimulationTrip,
)
from app.modules.runs.simulation_service import SimulationService
from app.modules.runs.worker import SimulationRecorder
from app.modules.trip_plans.schemas import (
    LineStringGeometrySchema,
    ResolvedTripPlanSchema,
)

router = APIRouter(prefix="/api/runs")
analytics_router = APIRouter(prefix="/api")
_settings = TypeAdapter(SimulationSettings)
_scenario = TypeAdapter(tuple[ScenarioEvent, ...])
RunWriteDep = Annotated[RunWriteServices, Depends(run_write_services, scope="function")]
PageLimit = Annotated[int, Field(ge=1, le=200)]
CursorParam = Annotated[str | None, Query(min_length=1)]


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
        lap=trip.assignment.lap if trip.assignment.repeat_forever else None,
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
        bus_count=len(run.settings.assignments),
        rules=RulesSchema.model_validate(run.settings.rules, from_attributes=True),
        settings=RunRequestSchema.model_validate(
            {
                **_settings.dump_python(run.settings, mode="json", exclude_none=True),
                "random_events": bool(run.settings.random_events),
            }
        ),
        generated_scenario=_scenario.dump_python(run.generated_scenario, mode="json"),
        recorded_from=run.recorded_from,
        recorded_to=run.recorded_to,
    )


@router.post(
    "",
    operation_id="startRun",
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
                    "schema": {
                        "oneOf": [
                            {"$ref": "#/components/schemas/RunRequestSchema"},
                            {"$ref": "#/components/schemas/RepeatSettingsSchema"},
                        ]
                    },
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
        if isinstance(body, dict) and "source_run_id" in body:
            repeat_req = RepeatSettingsSchema.model_validate(body)
            run = await services.simulations.repeat(
                repeat_req.source_run_id, idempotency_key
            )
        else:
            settings = _settings.validate_python(
                RunRequestSchema.model_validate(body).model_dump()
            )
            run = await services.simulations.start(settings, idempotency_key)
    except ValidationError as exc:
        raise _body_validation_error(exc) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RequestValidationError(
            [{"type": "json_invalid", "loc": ("body",), "msg": "Invalid JSON"}]
        ) from exc
    if run.state == "running":
        background.add_task(services.worker.start, run.run_id)
    response.headers["Location"] = f"/api/runs/{run.run_id}"
    return RunCreatedSchema(
        run_id=run.run_id,
        state="running",
        assignments=[
            _simulation_assignment(run, trip).model_copy(update={"state": "scheduled"})
            for trip in run.trips
            if trip.assignment.lap == 1
        ],
    )


def _run_filter(  # noqa: PLR0913
    *,
    created_from: AwareDatetime | None = None,
    created_to: AwareDatetime | None = None,
    route_id: Id | None = None,
    bus_id: Id | None = None,
    bus_count: Annotated[int | None, Query(ge=0)] = None,
    state: RunState | None = None,
    source: Source | None = None,
    scenario_kind: ScenarioKind | None = None,
) -> RunFilter:
    return RunFilter(
        created_from=created_from,
        created_to=created_to,
        route_id=route_id,
        bus_id=bus_id,
        bus_count=bus_count,
        state=state,
        source=source,
        scenario_kind=scenario_kind,
    )


RunFilterDep = Annotated[RunFilter, Depends(_run_filter)]


@router.get(
    "",
    operation_id="listRuns",
    responses={422: {"model": ErrorSchema | FormValidationErrorSchema}},
)
@inject
async def list_runs(
    service: FromDishka[RunService],
    flt: RunFilterDep,
    limit: PageLimit = 50,
    cursor: CursorParam = None,
) -> RunPageSchema:
    page = await service.list_runs(
        flt,
        limit=limit,
        cursor=cursor,
    )
    return RunPageSchema(
        items=[
            RunSummarySchema(
                run_id=item.run_id,
                source=item.source,
                state=item.state,
                created_at=item.created_at,
                route_ids=list(item.route_ids),
                bus_count=item.bus_count,
            )
            for item in page.items
        ],
        next_cursor=page.next_cursor,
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


public_router = APIRouter(prefix="/api/public")


@public_router.get("/summary")
@inject
async def public_summary(
    runs: FromDishka[RunService],
    snapshots: FromDishka[LiveRunService],
) -> PublicSummarySchema | None:
    page = await runs.list_runs(RunFilter(state="running"), limit=1)
    if not page.items:
        return None
    run = page.items[0]
    snapshot = await snapshots.get(run.run_id)
    summary = snapshot.summary
    if summary.state != "running":
        return None
    plans = (bus.assignment.plan for bus in snapshot.buses)
    directions = {
        (plan.direction_id, plan.plan_version): plan.geometry for plan in plans
    }
    return PublicSummarySchema(
        route_lines=[
            LineStringGeometrySchema.model_validate(line, from_attributes=True)
            for line in directions.values()
        ],
        buses=[
            PublicBusSchema(
                bus_id=bus.assignment.bus_id,
                coordinates=bus.last_point.observation.coordinates,
                connection=bus.connection,
            )
            for bus in snapshot.buses
            if bus.state == "running" and bus.last_point is not None
        ],
        simulation_at=summary.simulation_at,
        buses_on_line=summary.buses_on_line,
        bus_count=run.bus_count,
        open_deviations=summary.open_deviations,
        passed=summary.passed,
        failed=summary.failed,
        recent_events=[
            PublicEventSchema(
                kind=event.kind,
                bus_id=event.assignment.bus_id,
                route_id=event.assignment.plan.route_id,
                started_at=event.started_at,
            )
            for event in summary.recent_events
        ],
    )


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


def _detected_event_schema(event: DetectedEvent) -> DetectedEventItemSchema:
    return DetectedEventItemSchema(
        **_recorded_assignment(event.assignment).model_dump(),
        event_id=event.event_id,
        kind=event.kind,
        started_at=event.started_at,
        ended_at=event.ended_at,
        coordinates=event.coordinates,
        visit_id=event.visit_id,
    )


def _reference_event_schema(event: RecordedReferenceEvent) -> ReferenceEventSchema:
    return ReferenceEventSchema(
        **_recorded_assignment(event.assignment).model_dump(),
        event_id=event.event_id,
        scenario_id=event.scenario_id,
        kind=event.kind,
        started_at=event.started_at,
        ended_at=event.ended_at,
        coordinates=event.coordinates,
        visit_id=event.visit_id,
    )


def _export_gps_point_schema(point: ExportGpsPoint) -> ExportGpsPointSchema:
    obs = point.observation
    return ExportGpsPointSchema(
        **_recorded_assignment(point.assignment).model_dump(),
        seq=point.seq,
        observed_at=obs.observed_at,
        coordinates=obs.coordinates,
        speed_mps=obs.speed_mps,
        heading_deg=obs.heading_deg,
    )


def _trip_history_schema(item: TripHistory) -> TripHistorySchema:
    return TripHistorySchema(
        **_recorded_assignment(item.assignment).model_dump(),
        points=[
            TripHistoryPointSchema(
                run_id=pt.assignment.run_id,
                run_trip_id=pt.assignment.run_trip_id,
                bus_id=pt.assignment.bus_id,
                seq=pt.seq,
                observed_at=pt.observation.observed_at,
                coordinates=pt.observation.coordinates,
                speed_mps=pt.observation.speed_mps,
                heading_deg=pt.observation.heading_deg,
            )
            for pt in item.points
        ],
        distances=[
            DistanceSampleSchema.model_validate(sample, from_attributes=True)
            for sample in item.distances
        ],
        gaps=[GapSchema.model_validate(gap, from_attributes=True) for gap in item.gaps],
        episodes=[
            EpisodeSchema.model_validate(episode, from_attributes=True)
            for episode in item.episodes
        ],
        events=[_detected_event_schema(event) for event in item.events],
    )


def _comparison_schema(comp: Comparison) -> ComparisonSchema:
    return ComparisonSchema(
        run_id=comp.assignment.run_id,
        run_trip_id=comp.assignment.run_trip_id,
        available=comp.available,
        observed=DecisionSchema.model_validate(comp.observed, from_attributes=True)
        if comp.observed is not None
        else None,
        reference=DecisionSchema.model_validate(comp.reference, from_attributes=True)
        if comp.reference is not None
        else None,
        reference_events=[
            _reference_event_schema(event) for event in comp.reference_events
        ],
        detected_events=[
            _detected_event_schema(event) for event in comp.detected_events
        ],
        matches=[
            MatchSchema.model_validate(match, from_attributes=True)
            for match in comp.matches
        ],
        missing_observation_visit_ids=list(comp.missing_observation_visit_ids),
        reference_episodes=[
            EpisodeSchema.model_validate(episode, from_attributes=True)
            for episode in comp.reference_episodes
        ],
    )


_MEDIA_RANGES: dict[Literal["json", "csv"], tuple[str, ...]] = {
    "json": ("*/*", "application/*", "application/json"),
    "csv": ("*/*", "text/*", "text/csv"),
}


def _parse_accept_item(raw_part: str, index: int) -> tuple[str, float, int] | None:
    part = raw_part.strip()
    if not part:
        return None
    segments = [seg.strip() for seg in part.split(";")]
    media = segments[0].lower()
    q = 1.0
    for param in segments[1:]:
        if param.lower().startswith("q="):
            try:
                q = float(param[2:].strip())
            except ValueError as exc:
                code = "unsupported_format"
                raise NotAcceptableError(code) from exc
    if not (0.0 <= q <= 1.0):
        code = "unsupported_format"
        raise NotAcceptableError(code)
    return media, q, -index


def _negotiate_format(request: Request) -> Literal["json", "csv"]:
    accept = request.headers.get("accept")
    if accept is None or not accept.strip():
        return "json"
    ranges = [
        item
        for index, raw_part in enumerate(accept.split(","))
        if (item := _parse_accept_item(raw_part, index)) is not None
    ]
    candidates = []
    for target, media_ranges in _MEDIA_RANGES.items():
        matches = [
            (media_ranges.index(media), position, quality)
            for media, quality, position in ranges
            if media in media_ranges
        ]
        if not matches:
            continue
        specificity, position, quality = max(matches)
        if quality > 0:
            candidates.append((quality, specificity, position, target))
    if not candidates:
        code = "unsupported_format"
        raise NotAcceptableError(code)
    return max(candidates, key=lambda candidate: candidate[:3])[3]


def _format_dt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.isoformat().replace("+00:00", "Z")


def _csv_response(
    filename: str, headers: tuple[str, ...], rows: list[tuple[object, ...]]
) -> Response:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Vary": "Accept",
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get(
    "/{run_id}/history",
    operation_id="getHistory",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
    response_model_by_alias=True,
)
@inject
async def get_history(
    run_id: Id,
    from_at: Annotated[AwareDatetime, Query(alias="from")],
    to_at: Annotated[AwareDatetime, Query(alias="to")],
    service: FromDishka[RunService],
    run_trip_id: Id | None = None,
) -> HistorySchema:
    history: History = await service.get_history(
        run_id, from_at, to_at, run_trip_id=run_trip_id
    )
    return HistorySchema(
        from_at=history.from_at,
        to_at=history.to_at,
        trips=[_trip_history_schema(trip) for trip in history.trips],
    )


@router.get(
    "/{run_id}/trips/{run_trip_id}/comparison",
    operation_id="compareTrip",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
)
@inject
async def compare_trip_endpoint(
    run_id: Id,
    run_trip_id: Id,
    service: FromDishka[RunService],
) -> ComparisonSchema:
    comp = await service.get_comparison(run_id, run_trip_id)
    return _comparison_schema(comp)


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


_DATASET_HEADERS_SPEC = {
    "Vary": {"schema": {"type": "string", "enum": ["Accept"]}},
    "Content-Disposition": {"schema": {"type": "string"}},
}


@router.get(
    "/{run_id}/datasets/gps",
    operation_id="exportGps",
    response_model=list[ExportGpsPointSchema],
    responses={
        200: {
            "headers": _DATASET_HEADERS_SPEC,
            "content": {
                "text/csv": {"schema": {"type": "string"}},
            },
        },
        404: {"model": ErrorSchema},
        406: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
)
@inject
async def export_gps(
    request: Request,
    run_id: Id,
    service: FromDishka[RunService],
    run_trip_id: Id | None = None,
) -> Response:
    fmt = _negotiate_format(request)
    points = await service.export_gps_points(run_id, run_trip_id=run_trip_id)
    if fmt == "csv":
        headers = (
            "run_id",
            "run_trip_id",
            "trip_id",
            "route_id",
            "direction_id",
            "plan_version",
            "bus_id",
            "seq",
            "observed_at",
            "longitude",
            "latitude",
            "speed_mps",
            "heading_deg",
        )
        rows: list[tuple[object, ...]] = [
            (
                pt.assignment.run_id,
                pt.assignment.run_trip_id,
                pt.assignment.plan.trip_id,
                pt.assignment.plan.route_id,
                pt.assignment.plan.direction_id,
                pt.assignment.plan.plan_version,
                pt.assignment.bus_id,
                pt.seq,
                _format_dt(pt.observation.observed_at),
                pt.observation.coordinates[0],
                pt.observation.coordinates[1],
                pt.observation.speed_mps,
                ""
                if pt.observation.heading_deg is None
                else pt.observation.heading_deg,
            )
            for pt in points
        ]
        return _csv_response("gps.csv", headers, rows)
    payload = [_export_gps_point_schema(pt).model_dump(mode="json") for pt in points]
    return JSONResponse(
        content=payload,
        headers={
            "Vary": "Accept",
            "Content-Disposition": 'attachment; filename="gps.json"',
        },
    )


@router.get(
    "/{run_id}/datasets/reference-events",
    operation_id="exportReferenceEvents",
    response_model=list[ReferenceEventSchema],
    responses={
        200: {
            "headers": _DATASET_HEADERS_SPEC,
            "content": {
                "text/csv": {"schema": {"type": "string"}},
            },
        },
        404: {"model": ErrorSchema},
        406: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
)
@inject
async def export_reference_events(
    request: Request,
    run_id: Id,
    service: FromDishka[RunService],
    run_trip_id: Id | None = None,
) -> Response:
    fmt = _negotiate_format(request)
    events = await service.export_reference_events(run_id, run_trip_id=run_trip_id)
    if fmt == "csv":
        headers = (
            "run_id",
            "run_trip_id",
            "trip_id",
            "route_id",
            "direction_id",
            "plan_version",
            "bus_id",
            "event_id",
            "scenario_id",
            "kind",
            "started_at",
            "ended_at",
            "longitude",
            "latitude",
            "visit_id",
        )
        rows: list[tuple[object, ...]] = [
            (
                ev.assignment.run_id,
                ev.assignment.run_trip_id,
                ev.assignment.plan.trip_id,
                ev.assignment.plan.route_id,
                ev.assignment.plan.direction_id,
                ev.assignment.plan.plan_version,
                ev.assignment.bus_id,
                ev.event_id,
                ev.scenario_id or "",
                ev.kind,
                _format_dt(ev.started_at),
                _format_dt(ev.ended_at),
                ev.coordinates[0],
                ev.coordinates[1],
                ev.visit_id or "",
            )
            for ev in events
        ]
        return _csv_response("reference-events.csv", headers, rows)
    payload = [_reference_event_schema(ev).model_dump(mode="json") for ev in events]
    return JSONResponse(
        content=payload,
        headers={
            "Vary": "Accept",
            "Content-Disposition": 'attachment; filename="reference-events.json"',
        },
    )


@router.get(
    "/{run_id}/datasets/detected-events",
    operation_id="exportDetectedEvents",
    response_model=list[DetectedEventItemSchema],
    responses={
        200: {
            "headers": _DATASET_HEADERS_SPEC,
            "content": {
                "text/csv": {"schema": {"type": "string"}},
            },
        },
        404: {"model": ErrorSchema},
        406: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
)
@inject
async def export_detected_events(
    request: Request,
    run_id: Id,
    service: FromDishka[RunService],
    run_trip_id: Id | None = None,
) -> Response:
    fmt = _negotiate_format(request)
    events = await service.export_detected_events(run_id, run_trip_id=run_trip_id)
    if fmt == "csv":
        headers = (
            "run_id",
            "run_trip_id",
            "trip_id",
            "route_id",
            "direction_id",
            "plan_version",
            "bus_id",
            "event_id",
            "kind",
            "started_at",
            "ended_at",
            "longitude",
            "latitude",
            "visit_id",
        )
        rows: list[tuple[object, ...]] = [
            (
                ev.assignment.run_id,
                ev.assignment.run_trip_id,
                ev.assignment.plan.trip_id,
                ev.assignment.plan.route_id,
                ev.assignment.plan.direction_id,
                ev.assignment.plan.plan_version,
                ev.assignment.bus_id,
                ev.event_id,
                ev.kind,
                _format_dt(ev.started_at),
                _format_dt(ev.ended_at),
                "" if ev.coordinates is None else ev.coordinates[0],
                "" if ev.coordinates is None else ev.coordinates[1],
                ev.visit_id or "",
            )
            for ev in events
        ]
        return _csv_response("detected-events.csv", headers, rows)
    payload = [_detected_event_schema(ev).model_dump(mode="json") for ev in events]
    return JSONResponse(
        content=payload,
        headers={
            "Vary": "Accept",
            "Content-Disposition": 'attachment; filename="detected-events.json"',
        },
    )


@analytics_router.get(
    "/analytics",
    operation_id="getAnalytics",
    responses={422: {"model": ErrorSchema | FormValidationErrorSchema}},
)
@inject
async def get_analytics(  # noqa: PLR0913
    service: FromDishka[RunService],
    *,
    run_id: Id | None = None,
    route_id: Id | None = None,
    bus_id: Id | None = None,
    limit: PageLimit = 50,
    cursor: CursorParam = None,
) -> AnalyticsSchema:
    analytics = await service.get_analytics(
        run_id=run_id,
        route_id=route_id,
        bus_id=bus_id,
        limit=limit,
        cursor=cursor,
    )
    return AnalyticsSchema(
        totals=TotalsSchema.model_validate(analytics.totals, from_attributes=True),
        trips=[
            AnalyticsTripSchema(
                **_recorded_assignment(item.assignment).model_dump(),
                verdict=item.verdict,
                deviations=item.deviations,
                confirmed_fraction=item.confirmed_fraction,
            )
            for item in analytics.trips
        ],
        next_cursor=analytics.next_cursor,
    )
