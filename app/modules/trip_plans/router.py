from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.schemas import ErrorSchema, FormValidationErrorSchema
from app.db.seeds.trip_plans import OsmCatalog
from app.modules.trip_plans.catalog_import import import_routes
from app.modules.trip_plans.schemas import (
    DetourPathSchema,
    DirectionPlanSchema,
    DirectionRoadNetworkSchema,
    ResolvedTripPlanSchema,
    RouteSummarySchema,
    TripPlanSchema,
)
from app.modules.trip_plans.service import TripPlanService

router = APIRouter(prefix="/api")


@router.post(
    "/routes/import",
    status_code=201,
    responses={
        409: {"model": ErrorSchema},
        422: {"model": ErrorSchema | FormValidationErrorSchema},
    },
)
@inject
async def import_route_catalog(
    body: OsmCatalog, factory: FromDishka[async_sessionmaker[AsyncSession]]
) -> list[str]:
    return await import_routes(body, factory)


@router.get("/routes")
@inject
async def list_routes(
    service: FromDishka[TripPlanService],
) -> list[RouteSummarySchema]:
    routes = await service.list_routes()
    return [
        RouteSummarySchema.model_validate(route, from_attributes=True)
        for route in routes
    ]


@router.get(
    "/directions/{direction_id}",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema},
    },
)
@inject
async def get_direction(
    direction_id: str,
    service: FromDishka[TripPlanService],
) -> DirectionPlanSchema:
    direction = await service.get_direction(direction_id)
    return DirectionPlanSchema.model_validate(direction, from_attributes=True)


@router.get(
    "/directions/{direction_id}/road-network",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema},
    },
)
@inject
async def get_direction_road_network(
    direction_id: str,
    service: FromDishka[TripPlanService],
) -> DirectionRoadNetworkSchema:
    network = await service.get_direction_road_network(direction_id)
    return DirectionRoadNetworkSchema.model_validate(network, from_attributes=True)


@router.get(
    "/directions/{direction_id}/detour",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema},
    },
)
@inject
async def get_direction_detour(
    direction_id: str,
    service: FromDishka[TripPlanService],
    exit_node_id: int | None = None,
    rejoin_node_id: int | None = None,
) -> DetourPathSchema:
    detour = await service.get_direction_detour(
        direction_id=direction_id,
        exit_node_id=exit_node_id,
        rejoin_node_id=rejoin_node_id,
    )
    return DetourPathSchema.model_validate(detour, from_attributes=True)


@router.get(
    "/trips/{trip_id}/plan",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema},
    },
)
@inject
async def get_trip_plan(
    trip_id: str,
    service: FromDishka[TripPlanService],
) -> TripPlanSchema:
    plan = await service.get_trip_plan(trip_id)
    return TripPlanSchema.model_validate(plan, from_attributes=True)


@router.get(
    "/trips/{trip_id}/resolved-plan",
    responses={
        404: {"model": ErrorSchema},
        422: {"model": ErrorSchema},
    },
)
@inject
async def get_resolved_trip_plan(
    trip_id: str,
    service: FromDishka[TripPlanService],
) -> ResolvedTripPlanSchema:
    plan = await service.get_resolved_trip_plan(trip_id)
    return ResolvedTripPlanSchema.model_validate(plan, from_attributes=True)
