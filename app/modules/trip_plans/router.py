from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter

from app.core.schemas import ErrorSchema
from app.modules.trip_plans.schemas import (
    DirectionPlanSchema,
    RouteSummarySchema,
    TripPlanSchema,
)
from app.modules.trip_plans.service import TripPlanService

router = APIRouter(prefix="/api")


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
    responses={404: {"model": ErrorSchema}},
)
@inject
async def get_direction(
    direction_id: str,
    service: FromDishka[TripPlanService],
) -> DirectionPlanSchema:
    direction = await service.get_direction(direction_id)
    return DirectionPlanSchema.model_validate(direction, from_attributes=True)


@router.get(
    "/trips/{trip_id}/plan",
    responses={404: {"model": ErrorSchema}},
)
@inject
async def get_trip_plan(
    trip_id: str,
    service: FromDishka[TripPlanService],
) -> TripPlanSchema:
    plan = await service.get_trip_plan(trip_id)
    return TripPlanSchema.model_validate(plan, from_attributes=True)
