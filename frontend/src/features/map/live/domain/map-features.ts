import type { FeatureCollection, Point, MultiLineString } from "geojson";
import type { Bus, LiveRun } from "./live-run";
import { trackGeometry } from "./track-geometry";

const palette = [
  "#00796b",
  "#ae3ec9",
  "#c55316",
  "#6741d9",
  "#087f5b",
  "#a61e4d",
];
function busColor(id: string) {
  let hash = 0;
  for (const character of id)
    hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  return palette[hash % palette.length];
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
    const {
      lines,
      breaks,
      deviations: red,
      uncertainLines,
      boundaries,
    } = trackGeometry(track, maxGapMs);
    for (const [collection, coordinates] of [
      [tracks, lines],
      [deviations, red],
      [uncertain, uncertainLines],
    ] as const) {
      if (coordinates.length)
        collection.features.push({
          type: "Feature",
          properties: { runTripId: id, color: busColor(id) },
          geometry: { type: "MultiLineString", coordinates },
        });
    }
    for (const { kind, position, eventId } of boundaries)
      marks.features.push({
        type: "Feature",
        properties: { runTripId: id, kind, eventId },
        geometry: { type: "Point", coordinates: position },
      });
    for (const coordinates of breaks)
      gaps.features.push({
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates },
      });
  }
  return { tracks, deviations, uncertain, marks, gaps };
}

export function busFeatures(buses: Bus[]) {
  const markers = collection<Point>();
  for (const bus of buses) {
    if (!bus.last_point) continue;
    markers.features.push({
      type: "Feature",
      properties: {
        id: bus.run_trip_id,
        color: busColor(bus.run_trip_id),
        lost: bus.connection === "lost",
      },
      geometry: { type: "Point", coordinates: bus.last_point.coordinates },
    });
  }
  return markers;
}
