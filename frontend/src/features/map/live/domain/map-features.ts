import type { FeatureCollection, Point, MultiLineString } from "geojson";
import type { Bus, LiveRun } from "./live-run";
import { trackGeometry } from "./track-geometry";

export function colorKey(id: string) {
  let hash = 0;
  for (const character of id)
    hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  return hash;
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
          colorKey: colorKey(id),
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

export function busFeatures(buses: Bus[]) {
  const markers = collection<Point>();
  for (const bus of buses) {
    if (!bus.last_point) continue;
    markers.features.push({
      type: "Feature",
      properties: {
        id: bus.run_trip_id,
        colorKey: colorKey(bus.run_trip_id),
        lost: bus.connection === "lost",
      },
      geometry: { type: "Point", coordinates: bus.last_point.coordinates },
    });
  }
  return markers;
}
