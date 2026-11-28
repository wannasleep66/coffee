import type { Position } from "geojson";
import type { Track } from "./live-run";

import { trackGaps } from "./signal-gaps.ts";

type Sample = { position: Position | null; uncertain: boolean };
type Section = "normal" | "deviation" | "uncertain";

function collectSamples(track: Track) {
  const samples = new Map<number, Sample>();
  for (const point of track.points) {
    const at = Date.parse(point.observed_at);
    samples.set(at, { position: point.coordinates, uncertain: false });
  }
  for (const sample of track.distances) {
    const at = Date.parse(sample.at);
    samples.set(at, {
      position: sample.coordinates ?? samples.get(at)?.position ?? null,
      uncertain: sample.quality !== "observed",
    });
  }
  const boundaries: {
    kind: "exit" | "return";
    position: Position;
    eventId: string;
  }[] = [];
  const episodes = [...track.episodes.values()]
    .map((episode) => {
      const from = Date.parse(episode.started_at);
      const to = episode.ended_at ? Date.parse(episode.ended_at) : Infinity;
      function boundary(
        kind: "exit" | "return",
        at: number,
        position: Position,
      ) {
        boundaries.push({ kind, position, eventId: episode.event_id });
        samples.set(at, {
          position,
          uncertain: samples.get(at)?.uncertain ?? false,
        });
      }
      boundary("exit", from, episode.exit_coordinates);
      if (
        episode.end_reason === "returned" &&
        episode.ended_at &&
        episode.return_coordinates
      )
        boundary("return", to, episode.return_coordinates);
      return { from, to };
    })
    .sort((a, b) => a.from - b.from);

  return { samples, boundaries, episodes };
}

export function trackGeometry(track: Track, maxGapMs: number) {
  const { samples, boundaries, episodes } = collectSamples(track);
  const gaps = trackGaps(track, maxGapMs);
  const sections: Record<Section, Position[][]> = {
    normal: [],
    deviation: [],
    uncertain: [],
  };
  const uncertainPoints = new Map<number, Position>();
  let gapIndex = 0;
  let episodeIndex = 0;
  let previous:
    { at: number; position: Position; uncertain: boolean } | undefined;
  let previousSection: Section | undefined;
  let missingMeasurement = false;
  for (const [at, sample] of [...samples].sort(([a], [b]) => a - b)) {
    if (!sample.position) {
      missingMeasurement = true;
      continue;
    }
    const { position, uncertain } = sample;
    if (uncertain || missingMeasurement) uncertainPoints.set(at, position);
    if (previous) {
      while (gapIndex < gaps.length && gaps[gapIndex].to <= previous.at)
        gapIndex++;
      while (
        episodeIndex < episodes.length &&
        episodes[episodeIndex].to <= previous.at
      )
        episodeIndex++;
      const episode = episodes[episodeIndex];
      let section: Section = "normal";
      const crossesGap =
        gaps[gapIndex]?.from < at || at - previous.at > maxGapMs;
      const uncertainSample =
        previous.uncertain || uncertain || missingMeasurement;
      if (uncertainSample || crossesGap) {
        section = "uncertain";
        uncertainPoints.set(previous.at, previous.position);
        uncertainPoints.set(at, position);
      } else if (episode && episode.from <= previous.at && at <= episode.to) {
        section = "deviation";
      }
      const lines = sections[section];
      if (section === previousSection) lines[lines.length - 1].push(position);
      else lines.push([previous.position, position]);
      previousSection = section;
    }
    previous = { at, position, uncertain };
    missingMeasurement = false;
  }
  if (
    previous &&
    (missingMeasurement || gaps.some((gap) => previous.at < gap.to))
  )
    uncertainPoints.set(previous.at, previous.position);
  return {
    lines: sections.normal,
    deviations: sections.deviation,
    uncertainLines: sections.uncertain,
    breaks: [...uncertainPoints.values()],
    boundaries,
  };
}
