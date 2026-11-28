import { useState } from "react";
import { rqClient } from "@/shared/api/instance";
import { useMapSelection } from "@/shared/ui/map";
import { readDirectionPlan } from "../domain/direction-plan";

export const stopLayerId = "direction-stops";

export function useRoutePlan() {
  const catalog = rqClient.useQuery("get", "/api/routes");
  const [routeId, setRouteId] = useState<string | null>(null);
  const [directionChoice, setDirectionChoice] = useState<string | null>(null);
  const [showStops, setShowStops] = useState(true);
  const route = catalog.data?.find((item) => item.route_id === routeId);
  const direction = route?.directions.find(
    (item) => item.direction_id === directionChoice,
  );
  const directionId = direction?.direction_id;
  const query = rqClient.useQuery(
    "get",
    "/api/directions/{direction_id}",
    {
      params: { path: { direction_id: directionId ?? "" } },
    },
    { enabled: directionId !== undefined, select: readDirectionPlan },
  );
  const missingDirection =
    query.error &&
    "code" in query.error &&
    query.error.code === "direction_not_found";
  const plan =
    directionId !== undefined && !missingDirection ? query.data : undefined;
  const { selection, select, mapProps } = useMapSelection(
    plan && showStops ? { [stopLayerId]: plan.markers.features } : {},
  );

  function selectDirection(id: string | null) {
    setDirectionChoice(id);
    select(null);
  }

  function selectRoute(id: string | null) {
    setRouteId(id);
    const directions = catalog.data?.find(
      (item) => item.route_id === id,
    )?.directions;
    selectDirection(
      directions?.length === 1 ? directions[0].direction_id : null,
    );
  }

  function selectVisit(stopId: string) {
    setShowStops(true);
    select({ layerId: stopLayerId, id: stopId });
  }

  function toggleStops() {
    setShowStops(!showStops);
    select(null);
  }

  function refreshCatalog() {
    selectRoute(null);
    void catalog.refetch();
  }

  return {
    catalog,
    route,
    selectRoute,
    direction,
    selectDirection,
    query,
    missingDirection,
    refreshCatalog,
    plan,
    showStops,
    toggleStops,
    selectVisit,
    selection,
    mapProps,
  };
}
