import { useEffect, useEffectEvent, useMemo, useState } from "react";
import type { MapLink } from "@/shared/model/routes";
import type { LiveRun } from "../domain/live-run";
import { playbackFrame, recordingBounds, signalGaps } from "../domain/playback";

export function usePlayback(
  run: LiveRun,
  link: Pick<MapLink, "at" | "replay">,
) {
  const bounds = recordingBounds(run);
  const available = bounds !== null;
  const end = bounds?.to ?? Date.parse(run.at);
  const start = bounds?.from ?? end;
  const [clock, setClock] = useState(() => ({
    cursor: link.at ?? (link.replay || run.state !== "running" ? start : null),
    playing: link.replay && link.at === null && available && end > start,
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
