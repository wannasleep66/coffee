import type { RunSchemas } from "@/shared/api/schema";
import { eventNames } from "../../domain/event-names";
import type { Bus } from "../../domain/live-run";
import type { Interval } from "../../domain/signal-gaps";
import classes from "../../live-traffic.module.css";

export type EventSelection =
  { kind: "event"; id: string } | { kind: "gap"; interval: Interval };

export function EventList({
  visitEvents,
  episodes,
  gaps,
  selectedId,
  live,
  timezone,
  open,
}: {
  visitEvents: RunSchemas["DetectedEvent"][];
  episodes: { bus: Bus; value: RunSchemas["Episode"] }[];
  gaps: { bus: Bus; intervals: Interval[] }[];
  selectedId: string | null;
  live: boolean;
  timezone?: string;
  open: (id: string, selection: EventSelection) => void;
}) {
  const entries = [
    ...visitEvents.map((value) => ({
      bus: value,
      kind: value.kind,
      at: Date.parse(value.started_at),
      selection: { kind: "event" as const, id: value.event_id },
    })),
    ...episodes.map(({ bus, value }) => ({
      bus,
      kind: "deviation" as const,
      at: Date.parse(value.started_at),
      selection: { kind: "event" as const, id: value.event_id },
    })),
    ...gaps.flatMap(({ bus, intervals }) =>
      intervals.map((interval) => ({
        bus,
        kind: "gps_gap" as const,
        at: interval.from,
        selection: { kind: "gap" as const, interval },
      })),
    ),
  ]
    .filter(({ bus }) => !selectedId || bus.run_trip_id === selectedId)
    .sort((a, b) => b.at - a.at);
  if (!entries.length) return null;
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    timeStyle: "medium",
  });
  return (
    <section className={classes.Events}>
      <h2>{live ? "События в эфире" : "События в записи"}</h2>
      {entries.map(({ bus, at, kind, selection }) => (
        <button
          className={classes.Row}
          key={JSON.stringify([
            bus.run_trip_id,
            selection.kind,
            selection.kind === "event" ? selection.id : selection.interval.from,
          ])}
          onClick={() => open(bus.run_trip_id, selection)}
        >
          <i data-tone={kind === "gps_gap" ? "gap" : kind} />
          <span>
            <strong>{eventNames[kind]}</strong>
            <small>
              {bus.bus_id} · {time.format(at)}
            </small>
          </span>
        </button>
      ))}
    </section>
  );
}
