import type { Bus, LiveRun, Track } from "./live-run";

import { trackGaps, type Interval } from "./signal-gaps.ts";

export function recordingBounds(run: LiveRun): Interval | null {
  let from = Infinity;
  for (const track of run.tracks.values()) {
    const first = track.points[0];
    if (first) from = Math.min(from, Date.parse(first.observed_at));
  }
  if (!Number.isFinite(from)) return null;
  const to = Date.parse(
    run.state === "running" ? run.at : (run.recordedTo ?? run.at),
  );
  return { from, to: Math.max(from, to) };
}

export function signalGaps(run: LiveRun) {
  const result: { bus: Bus; intervals: Interval[] }[] = [];
  for (const bus of run.buses) {
    const track = run.tracks.get(bus.run_trip_id);
    if (!track) continue;
    const lostUntil =
      bus.connection === "lost" ? Date.parse(run.at) : undefined;
    const merged = trackGaps(track, run.maxGapMs, lostUntil);
    if (merged.length) result.push({ bus, intervals: merged });
  }
  return result;
}

function episodesAt(track: Track, cursor: number) {
  const episodes: Track["episodes"] = new Map();
  for (const [key, episode] of track.episodes) {
    if (Date.parse(episode.started_at) > cursor) continue;
    const endsLater = episode.ended_at && Date.parse(episode.ended_at) > cursor;
    const openEpisode = endsLater
      ? {
          ...episode,
          ended_at: null,
          return_coordinates: null,
          duration_s: null,
          end_reason: null,
        }
      : episode;
    episodes.set(key, openEpisode);
  }
  return episodes;
}

export function playbackFrame(
  run: LiveRun,
  cursor: number,
  gaps = signalGaps(run),
): LiveRun {
  if (run.state !== "running" && cursor >= Date.parse(run.recordedTo ?? run.at))
    return run;
  const at = new Date(cursor).toISOString();
  const tracks = new Map<string, Track>();
  const gapsByTrip = new Map(
    gaps.map((row) => [row.bus.run_trip_id, row.intervals]),
  );
  for (const [id, track] of run.tracks) {
    tracks.set(id, {
      points: track.points.filter(
        (point) => Date.parse(point.observed_at) <= cursor,
      ),
      distances: track.distances.filter(
        (sample) => Date.parse(sample.at) <= cursor,
      ),
      gaps: (gapsByTrip.get(id) ?? [])
        .filter((gap) => gap.from < cursor)
        .map((gap) => ({
          from: new Date(gap.from).toISOString(),
          to: new Date(Math.min(gap.to, cursor)).toISOString(),
        })),
      episodes: episodesAt(track, cursor),
    });
  }
  const buses = run.buses.map((bus): Bus => {
    const last_point = tracks.get(bus.run_trip_id)?.points.at(-1) ?? null;
    if (!last_point) return { ...bus, last_point, connection: "waiting" };
    const overdue = cursor - Date.parse(last_point.observed_at) > run.maxGapMs;
    const inGap = gapsByTrip
      .get(bus.run_trip_id)
      ?.some((gap) => gap.from < cursor && cursor < gap.to);
    return {
      ...bus,
      last_point,
      connection: overdue || inGap ? "lost" : "online",
    };
  });
  return { ...run, at, tracks, buses };
}
