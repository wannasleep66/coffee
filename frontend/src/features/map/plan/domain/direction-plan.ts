import { readDepartures } from "./trip-schedule";
import type { Feature, FeatureCollection, Point } from "geojson";
import type { MethodResponse } from "openapi-fetch";
import type { fetchClient } from "@/shared/api/instance";

type Direction = MethodResponse<
  typeof fetchClient,
  "get",
  "/api/directions/{direction_id}"
>;
type StopMarker = Feature<Point, { stopId: string }> & { id: string };

export function readDirectionPlan(direction: Direction) {
  const stopNames = new Map(
    direction.stops.map((stop) => [stop.stop_id, stop.name]),
  );
  const markers = {
    type: "FeatureCollection",
    features: direction.stops.map((stop): StopMarker => ({
      type: "Feature",
      id: stop.stop_id,
      properties: { stopId: stop.stop_id },
      geometry: { type: "Point", coordinates: stop.coordinates },
    })),
  } satisfies FeatureCollection<Point>;
  return {
    id: direction.direction_id,
    version: direction.plan_version,
    timezone: direction.timezone,
    trips: readDepartures(direction.trips, direction.timezone),
    geometry: direction.geometry,
    markers,
    visits: direction.visits.map((visit) => ({
      id: visit.visit_id,
      stopId: visit.stop_id,
      name: stopNames.get(visit.stop_id) ?? visit.stop_id,
    })),
  };
}

export type DirectionPlan = ReturnType<typeof readDirectionPlan>;
