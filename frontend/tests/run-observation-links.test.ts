import { expect, it } from "vitest";
import { readMapLink, routes } from "../src/shared/model/routes";

it("opens live buses in the summary", () => {
  const url = new URL(routes.liveFor("run-1", "trip-2"), "http://localhost");
  expect(url.pathname).toBe(routes.summaryFor("run-1"));
  expect(url.searchParams.get("view")).toBe("map");
  expect(readMapLink(url.searchParams)).toMatchObject({
    tripId: "trip-2",
    at: null,
    replay: false,
  });
});

it("opens recordings and timestamped incidents in Прогоны", () => {
  const runId = "run-1";
  const trip = "trip-2";
  const event = { event_id: "event-3", started_at: "2026-11-28T18:50:15Z" };
  const legacy = new URLSearchParams({
    run_id: runId,
    run_trip_id: trip,
    event_id: event.event_id,
    at: event.started_at,
  });
  const links = [
    [routes.recordingFor(runId), { tripId: null, replay: true, at: null }],
    [
      routes.eventOnMap(runId, trip, event),
      { eventId: event.event_id, at: Date.parse(event.started_at) },
    ],
    [
      routes.observationFor(runId, legacy),
      { eventId: event.event_id, at: Date.parse(event.started_at) },
    ],
    [routes.recordingFor(runId, trip), { replay: true }],
    [
      routes.intervalOnMap({
        ...event,
        run_id: runId,
        run_trip_id: trip,
        kind: "gps_loss",
        scenario_id: "gps",
      }),
      { replay: true, focusGap: true, at: Date.parse(event.started_at) },
    ],
  ] as const;
  for (const [href, selection] of links) {
    const url = new URL(href, "http://localhost");
    expect(url.pathname).toBe("/internal/archive/run-1/recording");
    expect(url.searchParams.has("view")).toBe(false);
    expect(url.searchParams.has("run_id")).toBe(false);
    expect(readMapLink(url.searchParams)).toMatchObject({
      tripId: trip,
      ...selection,
    });
  }
});
