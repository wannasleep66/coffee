import { useQueries } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";
import type { FeatureCollection, MultiLineString, Point } from "geojson";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import type { Bus } from "../domain/live-run";

type Plan = RunSchemas["PlanSnapshot"];
export function mapPlans(plans: Plan[]) {
  const geometry: MultiLineString = {
    type: "MultiLineString",
    coordinates: plans.map((plan) => plan.geometry.coordinates),
  };
  const stopsById = new Map<
    string,
    Plan["stops"][number] & { timezone: string }
  >();
  for (const plan of plans)
    for (const stop of plan.stops)
      if (!stopsById.has(stop.stop_id))
        stopsById.set(stop.stop_id, { ...stop, timezone: plan.timezone });
  const stops = [...stopsById.values()];
  const markers: FeatureCollection<Point> = {
    type: "FeatureCollection",
    features: stops.map((stop) => ({
      type: "Feature",
      properties: { id: stop.stop_id },
      geometry: { type: "Point", coordinates: stop.coordinates },
    })),
  };
  return {
    plans,
    geometry,
    stops,
    markers,
  };
}

function collectPlans(results: UseQueryResult<Plan, unknown>[]) {
  return {
    plans: results.flatMap(({ data }) => (data ? [data] : [])),
    reads: results.map(
      ({ data, dataUpdatedAt, isFetching, isError, refetch }) => ({
        data,
        dataUpdatedAt,
        isFetching,
        isError,
        refetch,
      }),
    ),
  };
}

export function useLivePlans(runId: string, buses: Bus[]) {
  const directions = new Map<string, Bus>();
  for (const bus of buses) {
    const key = JSON.stringify([bus.direction_id, bus.plan_version]);
    if (!directions.has(key)) directions.set(key, bus);
  }
  return useQueries({
    queries: [...directions.values()].map((bus) =>
      rqClient.queryOptions(
        "get",
        "/api/runs/{run_id}/trips/{run_trip_id}/plan",
        {
          params: { path: { run_id: runId, run_trip_id: bus.run_trip_id } },
        },
        { staleTime: Infinity },
      ),
    ),
    combine: collectPlans,
  });
}
