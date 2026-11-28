import type { RunSchemas } from "@/shared/api/schema";
import type { LiveEvent } from "./live-event";

export type Bus = RunSchemas["LiveBus"];
type Point = RunSchemas["GpsPoint"];
type Gap = Pick<RunSchemas["Gap"], "from" | "to">;
export type Track = {
  points: Point[];
  gaps: Gap[];
  distances: RunSchemas["DistanceSample"][];
  episodes: Map<string, RunSchemas["Episode"]>;
};
function emptyTrack(): Track {
  return { points: [], gaps: [], distances: [], episodes: new Map() };
}
export type LiveRun = {
  revision: number;
  at: string;
  recordedFrom: string | null;
  recordedTo: string | null;
  state: RunSchemas["RunState"];
  buses: Bus[];
  tracks: Map<string, Track>;
  maxGapMs: number;
  routeTolerance?: number;
  gpsIntervalS?: number;
};

// Keep status changes visible even when GPS measurements are far apart.
export function livePollInterval(gpsIntervalS?: number) {
  return Math.max(1, Math.round(Math.min(gpsIntervalS ?? 5, 5) * 1000));
}

function mergePoints(points: Point[], additions: Point[]) {
  const bySeq = new Map(points.map((p) => [p.seq, p]));
  for (const p of additions) bySeq.set(p.seq, p);
  return [...bySeq.values()].sort((a, b) => a.seq - b.seq);
}

export function readSnapshot(
  live: RunSchemas["Live"],
  history: RunSchemas["History"] | undefined,
  maxGapMs: number,
  prior?: LiveRun,
  recording?: Pick<
    RunSchemas["RunDetail"],
    "recorded_from" | "recorded_to" | "rules" | "settings"
  >,
): LiveRun {
  const tracks = new Map(prior?.tracks);
  for (const trip of history?.trips ?? []) {
    const old = tracks.get(trip.run_trip_id) ?? emptyTrack();
    const gaps = new Map(old.gaps.map((gap) => [gap.from, gap]));
    for (const gap of trip.gaps) gaps.set(gap.from, gap);
    const distances = new Map(
      old.distances.map((sample) => [Date.parse(sample.at), sample]),
    );
    for (const sample of trip.distances)
      distances.set(Date.parse(sample.at), sample);
    const episodes = new Map(old.episodes);
    for (const episode of trip.episodes)
      episodes.set(episode.event_id, episode);
    tracks.set(trip.run_trip_id, {
      distances: [...distances.values()],
      episodes,
      points: mergePoints(old.points, trip.points),
      gaps: [...gaps.values()],
    });
  }
  for (const { run_trip_id, episode } of live.open_episodes) {
    const track = tracks.get(run_trip_id) ?? emptyTrack();
    // History can already contain the return recorded after the live snapshot.
    if (track.episodes.get(episode.event_id)?.ended_at) continue;
    tracks.set(run_trip_id, {
      ...track,
      episodes: new Map(track.episodes).set(episode.event_id, episode),
    });
  }
  for (const bus of live.buses) {
    if (!bus.last_point) continue;
    const track = tracks.get(bus.run_trip_id) ?? emptyTrack();
    tracks.set(bus.run_trip_id, {
      ...track,
      points: mergePoints(track.points, [bus.last_point]),
    });
  }
  return {
    revision: live.revision,
    at: live.summary.simulation_at,
    state: live.summary.state,
    recordedFrom: recording
      ? recording.recorded_from
      : (prior?.recordedFrom ?? history?.from ?? null),
    recordedTo: recording ? recording.recorded_to : (prior?.recordedTo ?? null),
    buses: live.buses,
    maxGapMs,
    gpsIntervalS:
      recording?.settings?.motion.gps_interval_s ?? prior?.gpsIntervalS,
    routeTolerance: recording?.rules.route_tolerance_m ?? prior?.routeTolerance,
    tracks,
  };
}

// An unknown assignment or a missing revision requires an authoritative snapshot.
export function applyEvent(
  run: LiveRun,
  event: LiveEvent,
): LiveRun | undefined {
  const { revision } = event.payload;
  if (revision <= run.revision) return run;
  if (revision !== run.revision + 1) return;
  const next = { ...run, revision };
  if (event.type === "run_updated") {
    const { simulation_at, state } = event.payload;
    return {
      ...next,
      at: simulation_at,
      state,
      buses: run.buses.map((bus) =>
        bus.connection === "online" &&
        bus.last_point &&
        Date.parse(simulation_at) - Date.parse(bus.last_point.observed_at) >
          run.maxGapMs
          ? { ...bus, connection: "lost" }
          : bus,
      ),
    };
  }
  const id = event.payload.run_trip_id;
  const bus = run.buses.find((item) => item.run_trip_id === id);
  if (!bus) return;
  if (event.type === "visit_updated") return next;
  if (event.type === "episode_updated") {
    const track = run.tracks.get(id) ?? emptyTrack();
    const episode = event.payload.episode;
    const episodes = new Map(track.episodes).set(episode.event_id, episode);
    return {
      ...next,
      tracks: new Map(run.tracks).set(id, { ...track, episodes }),
    };
  }
  let updated: Bus;
  if (event.type === "trip_updated") {
    const { state } = event.payload;
    const finished =
      state === "completed" || state === "failed" || state === "interrupted";
    updated = {
      ...bus,
      state,
      connection: finished ? "finished" : bus.connection,
    };
  } else {
    const point = event.payload;
    if (bus.bus_id !== point.bus_id) return;
    const old = run.tracks.get(id) ?? emptyTrack();
    const points = old.points;
    const latest = points.at(-1);
    const ordered =
      !latest || latest.seq < point.seq
        ? [...points, point]
        : mergePoints(points, [point]);
    next.tracks = new Map(run.tracks).set(id, {
      ...old,
      points: ordered,
    });
    const last = ordered[ordered.length - 1];
    const lost =
      Date.parse(run.at) - Date.parse(last.observed_at) > run.maxGapMs;
    updated = {
      ...bus,
      last_point: last,
      connection:
        bus.connection === "finished" ? "finished" : lost ? "lost" : "online",
    };
  }
  return {
    ...next,
    buses: run.buses.map((item) => (item === bus ? updated : item)),
  };
}
