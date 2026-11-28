import { expect, it } from "vitest";
import type { Track } from "../src/features/map/live/domain/live-run";
import { trackFeatures } from "../src/features/map/live/domain/map-features";

const stamp = (s: number) =>
  new Date(Date.UTC(2026, 0, 1, 0, 0, s)).toISOString();
const points: Track["points"] = [0, 5, 10, 15, 20, 60].map((s, i) => ({
  run_id: "run",
  run_trip_id: "trip",
  bus_id: "bus",
  seq: i + 1,
  observed_at: stamp(s),
  coordinates: [65 + i * 0.01, 57],
  speed_mps: 5,
  heading_deg: null,
}));

it("keeps adjoining detector episodes individually selectable and separates missing GPS from observed movement", () => {
  const track: Track = {
    points,
    distances: [],
    gaps: [{ from: stamp(20), to: stamp(60) }],
    episodes: new Map(),
  };
  for (const [i, id] of ["first", "second"].entries())
    track.episodes.set(id, {
      event_id: id,
      from_visit_id: "v1",
      to_visit_id: "v2",
      started_at: stamp(i * 10),
      ended_at: stamp(i * 10 + 10),
      duration_s: 10,
      max_distance_m: 90,
      end_reason: "returned",
      exit_coordinates: points[i * 2].coordinates,
      return_coordinates: points[i * 2 + 2].coordinates,
    });
  const { deviations, marks, uncertain } = trackFeatures(
    new Map([["trip", track]]),
    30000,
  );
  expect(deviations.features.map((f) => f.properties?.eventId)).toEqual([
    "first",
    "second",
  ]);
  expect(
    marks.features.map((f) => [f.properties?.eventId, f.properties?.kind]),
  ).toEqual([
    ["first", "exit"],
    ["first", "return"],
    ["second", "exit"],
    ["second", "return"],
  ]);
  expect(
    uncertain.features.map((f) => [f.properties?.from, f.properties?.to]),
  ).toEqual([[Date.parse(stamp(20)), Date.parse(stamp(60))]]);
  const outlier = {
    ...track,
    episodes: new Map(),
    points: [points[0], { ...points[1], coordinates: [66, 58] }, points[2]],
  };
  expect(
    trackFeatures(new Map([["trip", outlier]]), 30000).deviations.features,
  ).toHaveLength(0);
});
