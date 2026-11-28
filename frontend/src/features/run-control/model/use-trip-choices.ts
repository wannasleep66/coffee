import { useQueries } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import type { Assignment } from "../domain/settings";

export function useTripChoices() {
  const catalog = rqClient.useQuery("get", "/api/routes");
  const directions =
    catalog.data?.flatMap((route) =>
      route.directions.map((direction) => ({
        ...direction,
        routeName: route.name,
        routeId: route.route_id,
      })),
    ) ?? [];
  const plans = useQueries({
    queries: directions.map(({ direction_id }) =>
      rqClient.queryOptions("get", "/api/directions/{direction_id}", {
        params: { path: { direction_id } },
      }),
    ),
  });
  const trips = plans.flatMap(
    ({ data: plan }, i) =>
      plan?.trips.map((trip) => ({
        ...trip,
        plan_version: plan.plan_version,
        timezone: plan.timezone,
        direction: directions[i],
      })) ?? [],
  );
  function selectedTrip(assignment: Assignment) {
    return trips.find(
      (trip) =>
        trip.trip_id === assignment.trip_id &&
        trip.plan_version === assignment.plan_version,
    );
  }
  function assignTrip(
    assignment: Assignment,
    tripId: string | null,
  ): Assignment {
    const trip = trips.find((item) => item.trip_id === tripId);
    return {
      ...assignment,
      trip_id: trip?.trip_id ?? "",
      plan_version: trip?.plan_version ?? "",
    };
  }
  async function refresh() {
    await Promise.all([
      catalog.refetch(),
      ...plans.map((plan) => plan.refetch()),
    ]);
  }
  return {
    catalog,
    directions,
    plans,
    trips,
    selectedTrip,
    assignTrip,
    loading: catalog.isPending || plans.some((plan) => plan.isPending),
    failed: catalog.isError || plans.some((plan) => plan.isError),
    refresh,
  };
}
