from app.core.errors import EntityNotFoundError
from app.modules.trip_plans.domain import (
    DirectionPlan,
    DirectionRoadNetwork,
    RouteSummary,
    TripSchedulePlan,
)
from app.modules.trip_plans.repository import TripPlanRepository


class TripPlanService:
    def __init__(self, repository: TripPlanRepository) -> None:
        self.repository = repository

    async def list_routes(self) -> list[RouteSummary]:
        return await self.repository.list_routes()

    async def get_direction(self, direction_id: str) -> DirectionPlan:
        direction = await self.repository.find_direction(direction_id)
        if direction is None:
            code = "direction_not_found"
            raise EntityNotFoundError(code)
        return direction

    async def get_trip_plan(self, trip_id: str) -> TripSchedulePlan:
        trip_plan = await self.repository.find_trip_plan(trip_id)
        if trip_plan is None:
            code = "trip_not_found"
            raise EntityNotFoundError(code)
        return trip_plan

    async def get_direction_road_network(
        self, direction_id: str
    ) -> DirectionRoadNetwork:
        network = await self.repository.find_direction_road_network(direction_id)
        if network is None:
            code = "direction_not_found"
            raise EntityNotFoundError(code)
        return network
