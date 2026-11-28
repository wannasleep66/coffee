import { expect, it } from "vitest";
import {
  generateEvents,
  eventKinds,
  type EventChances,
} from "../src/features/run-control/domain/generate-scenario";
import { eventProblem } from "../src/features/run-control/domain/scenario";
import { importAssignments } from "../src/features/run-control/domain/assignment-file";

const visits = ["start", "finish"].map((visit_id, index) => ({
  visit_id,
  planned_at: new Date(index * 60000).toISOString(),
}));
const chances = (percent: number) =>
  Object.fromEntries(eventKinds.map((kind) => [kind, percent])) as EventChances;

it("generates only enabled events with valid stops, unique IDs and bounded intervals", () => {
  expect(generateEvents(visits, chances(0), true)).toEqual([]);
  for (let n = 0; n < 50; n++) {
    const events = generateEvents(
      visits,
      { ...chances(100), gps_noise: 0 },
      false,
    );
    expect(events.map((e) => e.kind).sort()).toEqual([
      "early",
      "gps_loss",
      "gps_outlier",
      "late",
      "traffic",
    ]);
    expect(new Set(events.map((e) => e.scenario_id)).size).toBe(events.length);
    for (const event of events) {
      expect(eventProblem(event, visits, events)).toBeUndefined();
      if ("offset_s" in event) expect(event.offset_s).toBeLessThan(60);
      if ("duration_s" in event)
        expect(event.offset_s + event.duration_s).toBeLessThanOrEqual(60);
    }
  }
  expect(generateEvents(visits, chances(100), true)).toHaveLength(7);
});

it("resolves imported assignments against the catalog and rejects conflicts atomically", () => {
  const trips = [{ trip_id: "t101", plan_version: "v1" }];
  const input = [{ bus_id: "b1", trip_id: "t101" }];
  const expected = [{ ...trips[0], bus_id: "b1", repeat_forever: false }];
  expect(importAssignments(JSON.stringify(input), trips, [])).toEqual(expected);
  expect(
    importAssignments(JSON.stringify({ assignments: input }), trips, []),
  ).toEqual(expected);
  expect(() =>
    importAssignments(JSON.stringify(input), trips, expected),
  ).toThrow("свой идентификатор");
  expect(() =>
    importAssignments(
      JSON.stringify([{ ...input[0], plan_version: "old" }]),
      trips,
      [],
    ),
  ).toThrow("В каталоге нет");
  expect(() => importAssignments("[]", trips, [])).toThrow();
});
