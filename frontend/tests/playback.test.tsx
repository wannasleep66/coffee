// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { LiveRun, Track } from "../src/features/map/live/domain/live-run";
import { usePlayback } from "../src/features/map/live/model/use-playback";

afterEach(cleanup);
const origin = Date.parse("2026-11-28T18:00:00Z");
const stamp = (seconds: number) =>
  new Date(origin + seconds * 1000).toISOString();
function track(trip: string, first: number): Track {
  return {
    points: [
      {
        seq: 1,
        run_id: "run",
        run_trip_id: trip,
        bus_id: trip,
        observed_at: stamp(first),
        coordinates: [65, 57],
        speed_mps: 0,
        heading_deg: null,
      },
    ],
    episodes: new Map(),
    distances: [],
    gaps: [],
  };
}
const run: LiveRun = {
  state: "running",
  at: stamp(30),
  recordedFrom: stamp(0),
  recordedTo: null,
  buses: [],
  tracks: new Map([
    ["early", track("early", 1)],
    ["late", track("late", 15)],
  ]),
  revision: 1,
  maxGapMs: 30000,
};

it("opens a trip recording at its first observation and an event at its own time", () => {
  const replay = renderHook(() =>
    usePlayback(run, { tripId: "late", at: null, replay: true }),
  );
  expect(replay.result.current.at).toBe(Date.parse(stamp(15)));
  expect(replay.result.current.playing).toBe(false);
  const event = renderHook(() =>
    usePlayback(run, {
      tripId: "late",
      at: Date.parse(stamp(21)),
      replay: false,
    }),
  );
  expect(event.result.current.at).toBe(Date.parse(stamp(21)));
  expect(event.result.current.playing).toBe(false);
  expect(event.result.current.live).toBe(false);
  const archive = renderHook(() =>
    usePlayback(run, { tripId: null, at: null, replay: true }),
  );
  expect(archive.result.current.playing).toBe(false);
  expect(archive.result.current.at).toBe(Date.parse(stamp(1)));
  expect(archive.result.current.start).toBe(Date.parse(stamp(1)));
});
it("keeps a paused live frame while recording advances and returns to the latest frame", () => {
  const link = { tripId: null, at: null, replay: false };
  const view = renderHook(({ snapshot }) => usePlayback(snapshot, link), {
    initialProps: { snapshot: run },
  });
  act(() => view.result.current.toggle());
  view.rerender({ snapshot: { ...run, at: stamp(50) } });
  expect(view.result.current.at).toBe(Date.parse(stamp(30)));
  act(() => view.result.current.setSpeed(2));
  act(() => view.result.current.seek(Date.parse(stamp(19))));
  expect(view.result.current.speed).toBe(2);
  act(() => view.result.current.setSpeed(1));
  expect(view.result.current.at).toBe(Date.parse(stamp(19)));
  act(() => view.result.current.goLive());
  expect(view.result.current.live).toBe(true);
  expect(view.result.current.at).toBe(Date.parse(stamp(50)));
});
it("shows an empty recording before the first GPS observation", () => {
  const view = renderHook(() =>
    usePlayback(
      { ...run, tracks: new Map() },
      { tripId: null, at: null, replay: true },
    ),
  );
  expect(view.result.current.available).toBe(false);
});

it("opens a reference interval before the first GPS point at the archived time", () => {
  const view = renderHook(() =>
    usePlayback(
      { ...run, state: "completed", recordedTo: stamp(30) },
      { tripId: "late", at: origin, replay: true },
    ),
  );
  expect(view.result.current.at).toBe(origin);
  expect(view.result.current.playing).toBe(false);
  expect(view.result.current.frame.tracks.get("late")?.points).toEqual([]);
});
