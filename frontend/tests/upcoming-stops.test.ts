import { expect, it } from "vitest";
import { upcomingStops } from "../src/features/map/live/domain/upcoming-stops";

const plan = ["loop", "b", "c", "loop", "d", "e"].map((stop_id, position) => ({
  position,
  visit_id: String(position),
  stop_id,
  stop_name: stop_id,
  planned_at: `2025-04-01T08:0${position}:00Z`,
  coordinates: [0, 0] as [number, number],
  event: "arrival" as const,
  source: "published" as const,
}));
const results = plan.map((visit) => ({
  ...visit,
  status: visit.position === 1 ? ("confirmed" as const) : ("pending" as const),
  observed_at: null,
  schedule_status: null,
  delta_s: null,
}));

it("shows three visits after the latest confirmation, including a return to the same stop", () => {
  expect(upcomingStops([...plan].reverse(), results, true)).toEqual(
    plan.slice(2, 5),
  );
  expect(upcomingStops(plan, results, false)).toEqual([]);
});

it("uses the playback cursor for scheduled stops even when the recorded trip has ended", () => {
  expect(
    upcomingStops(plan, results, false, Date.parse(plan[1].planned_at)),
  ).toEqual(plan.slice(1, 4));
});
