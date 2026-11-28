import type { RunSchemas } from "@/shared/api/schema";
import type {
  FeatureCollection,
  LineString,
  Point,
  MultiLineString,
} from "geojson";
import type { Bus, LiveRun, Track } from "./live-run";
import { trackGeometry } from "./track-geometry";

export const primaryRouteLayer = "live-plans";
export const secondaryRouteLayer = "live-other-routes";
// The solid casing gives even dashed routes a continuous click target.
export const routePickLayers = [
  primaryRouteLayer + "-casing",
  secondaryRouteLayer + "-casing",
];

export function routeFeatures(
  plans: Pick<RunSchemas["PlanSnapshot"], "route_id" | "geometry">[],
): FeatureCollection<LineString> {
  return {
    type: "FeatureCollection",
    features: plans.map((plan) => ({
      type: "Feature",
      geometry: plan.geometry,
      properties: { routeId: plan.route_id },
    })),
  };
}

export function busTone(bus: Bus, track?: Track) {
  if (bus.connection === "lost") return "gap";
  if (
    track &&
    Array.from(track.episodes.values()).some((episode) => !episode.ended_at)
  )
    return "deviation";
  return "track";
}

function collection<T extends MultiLineString | Point>(): FeatureCollection<T> {
  return { type: "FeatureCollection", features: [] };
}

export function trackFeatures(tripTracks: LiveRun["tracks"], maxGapMs: number) {
  const tracks = collection<MultiLineString>();
  const gaps = collection<Point>();
  const deviations = collection<MultiLineString>();
  const uncertain = collection<MultiLineString>();
  const marks = collection<Point>();
  for (const [id, track] of tripTracks) {
    const { sections, breaks, boundaries } = trackGeometry(track, maxGapMs);
    for (const section of sections) {
      const target = { normal: tracks, deviation: deviations, uncertain }[
        section.kind
      ];
      target.features.push({
        type: "Feature",
        properties: {
          runTripId: id,
          eventId: section.eventId,
          from: section.from,
          to: section.to,
        },
        geometry: {
          type: "MultiLineString",
          coordinates: [section.coordinates],
        },
      });
    }
    for (const { kind, position, eventId } of boundaries)
      marks.features.push({
        type: "Feature",
        properties: { runTripId: id, kind, eventId },
        geometry: { type: "Point", coordinates: position },
      });
    for (const [at, coordinates] of breaks)
      gaps.features.push({
        type: "Feature",
        properties: { runTripId: id, from: at, to: at },
        geometry: { type: "Point", coordinates },
      });
  }
  return { tracks, deviations, uncertain, marks, gaps };
}

export function busFeatures({ buses, tracks }: LiveRun) {
  const markers = collection<Point>();
  for (const bus of buses) {
    if (!bus.last_point) continue;
    markers.features.push({
      type: "Feature",
      properties: {
        id: bus.run_trip_id,
        tone: busTone(bus, tracks.get(bus.run_trip_id)),
      },
      geometry: { type: "Point", coordinates: bus.last_point.coordinates },
    });
  }
  return markers;
}
