import { useEffect, useEffectEvent, useMemo, useState } from "react";
import type { MapLink } from "@/shared/model/routes";
import type { LiveRun } from "../domain/live-run";
import { playbackFrame, recordingBounds, signalGaps } from "../domain/playback";

export function usePlayback(
  run: LiveRun,
  link: Pick<MapLink, "at" | "replay" | "tripId">,
) {
  const bounds = recordingBounds(run);
  // An event can precede the first observation, including a loss covering the whole trip.
  const recordedStart =
    link.at !== null && run.recordedFrom
      ? Date.parse(run.recordedFrom)
      : undefined;
  const available = bounds !== null || recordedStart !== undefined;
  const end = bounds?.to ?? Date.parse(run.at);
  const start = recordedStart ?? bounds?.from ?? end;
  const firstPoint = link.tripId && run.tracks.get(link.tripId)?.points[0];
  const entry = firstPoint ? Date.parse(firstPoint.observed_at) : start;
  const [clock, setClock] = useState(() => ({
    cursor: link.at ?? (link.replay || run.state !== "running" ? entry : null),
    playing: false,
  }));
  const [speed, setSpeed] = useState(1);
  const live = clock.cursor === null && run.state === "running";
  const at = Math.min(end, Math.max(start, clock.cursor ?? end));

  const advance = useEffectEvent((elapsed: number) => {
    setClock((previous) => {
      if (!previous.playing) return previous;
      const cursor = Math.min(
        end,
        (previous.cursor ?? start) + elapsed * speed,
      );
      return { cursor, playing: cursor < end || run.state === "running" };
    });
  });
  useEffect(() => {
    if (!clock.playing) return;
    let last = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      advance(now - last);
      last = now;
    }, 250);
    return () => window.clearInterval(timer);
  }, [clock.playing]);

  const gaps = useMemo(() => signalGaps(run), [run]);
  const frame = useMemo(
    () => (live || !available ? run : playbackFrame(run, at, gaps)),
    [live, available, run, at, gaps],
  );
  return {
    frame,
    gaps,
    live,
    playing: clock.playing,
    speed,
    setSpeed,
    start,
    end,
    at,
    available,
    toggle() {
      if (live || clock.playing) setClock({ cursor: at, playing: false });
      else
        setClock({
          cursor: at >= end && run.state !== "running" ? start : at,
          playing: true,
        });
    },
    seek(value: number) {
      setClock({
        cursor: Math.min(end, Math.max(start, value)),
        playing: false,
      });
    },
    goLive() {
      setClock({ cursor: null, playing: false });
    },
  };
}
