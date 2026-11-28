import {
  eventLabels,
  newEvent,
  type EventKind,
  type ScenarioEvent,
} from "./scenario";

export const eventKinds = Object.keys(eventLabels) as EventKind[];
export type EventChances = Record<EventKind, number>;

export function pick<T>(items: readonly T[]): T {
  return items[Math.floor(Math.random() * items.length)];
}

function integer(min: number, max: number) {
  return min + Math.floor(Math.random() * (max - min + 1));
}

export function generateEvents(
  visits: readonly { visit_id: string; planned_at: string }[],
  chances: EventChances,
  detourAvailable: boolean,
): ScenarioEvent[] {
  const stops = [...visits];
  const seconds =
    visits.length > 1
      ? Math.max(
          1,
          Math.floor(
            (Date.parse(visits[visits.length - 1].planned_at) -
              Date.parse(visits[0].planned_at)) /
              1000,
          ),
        )
      : 1;
  const events: ScenarioEvent[] = [];
  for (const kind of eventKinds) {
    if (
      Math.random() * 100 >= chances[kind] ||
      (kind === "detour" && !detourAvailable)
    )
      continue;
    const event = newEvent(
      kind,
      crypto.getRandomValues(new Uint32Array(4)).join("-"),
    );
    if ("visit_id" in event) {
      if (!stops.length) continue;
      const [stop] = stops.splice(integer(0, stops.length - 1), 1);
      event.visit_id = stop.visit_id;
      if (event.kind === "early") event.advance_s = integer(15, 180);
      else event.delay_s = integer(30, 300);
    }
    if ("offset_s" in event) event.offset_s = integer(0, seconds - 1);
    if ("duration_s" in event)
      event.duration_s = integer(1, Math.min(180, seconds - event.offset_s));
    if (event.kind === "traffic") event.speed_factor = integer(15, 80) / 100;
    if (event.kind === "gps_noise") event.max_offset_m = integer(10, 75);
    if (event.kind === "gps_outlier") event.offset_m = integer(60, 250);
    events.push(event);
  }
  return events;
}
