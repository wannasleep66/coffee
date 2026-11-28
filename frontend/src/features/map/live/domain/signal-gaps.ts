import type { Track } from "./live-run";

export type Interval = { from: number; to: number };

// Include both detector gaps and intervals without a GPS measurement.
export function trackGaps(track: Track, maxGapMs: number, lostUntil?: number) {
  const gaps = track.gaps.map(({ from, to }) => ({
    from: Date.parse(from),
    to: Date.parse(to),
  }));
  let previous: number | undefined;
  for (const point of track.points) {
    const time = Date.parse(point.observed_at);
    if (previous !== undefined && time - previous > maxGapMs)
      gaps.push({ from: previous, to: time });
    previous = time;
  }
  if (
    previous !== undefined &&
    lostUntil !== undefined &&
    previous < lostUntil
  ) {
    gaps.push({ from: previous, to: lostUntil });
  }
  const merged: Interval[] = [];
  for (const gap of gaps.sort((a, b) => a.from - b.from)) {
    const last = merged.at(-1);
    if (last && gap.from <= last.to) last.to = Math.max(last.to, gap.to);
    else merged.push(gap);
  }
  return merged;
}
