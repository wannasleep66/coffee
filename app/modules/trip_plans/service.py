from app.core.errors import EntityNotFoundError
from app.modules.trip_plans.domain import (
    DetourPath,
    DirectionPlan,
    DirectionRoadNetwork,
    ResolvedTripPlan,
    RouteSummary,
    TripSchedulePlan,
)
from app.modules.trip_plans.graph import build_detour_path
from app.modules.trip_plans.repository import TripPlanRepository
from app.modules.trip_plans.seed import build_urban_catalog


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

    async def get_resolved_trip_plan(self, trip_id: str) -> ResolvedTripPlan:
        plan = await self.repository.find_resolved_trip_plan(trip_id)
        if plan is None:
            code = "trip_not_found"
            raise EntityNotFoundError(code)
        return plan

    async def get_direction_road_network(
        self, direction_id: str
    ) -> DirectionRoadNetwork:
        network = await self.repository.find_direction_road_network(direction_id)
        if network is None:
            code = "direction_not_found"
            raise EntityNotFoundError(code)
        return network

    async def get_direction_detour(
        self,
        direction_id: str,
        exit_node_id: int | None = None,
        rejoin_node_id: int | None = None,
    ) -> DetourPath:
        network = await self.get_direction_road_network(direction_id)
        return build_detour_path(
            network=network,
            exit_node_id=exit_node_id,
            rejoin_node_id=rejoin_node_id,
        )

    async def ensure_default_catalog(self) -> bool:
        if not await self.repository.is_catalog_empty():
            return False
        await self.repository.replace_catalog(build_urban_catalog())
        return True
