import type { RunSchemas } from "@/shared/api/schema";
import type { Bus } from "../../domain/live-run";
import type { Interval } from "../../domain/signal-gaps";
import classes from "../../live-traffic.module.css";

export type EventSelection =
  { kind: "episode"; id: string } | { kind: "gap"; interval: Interval };

export function EventList({
  episodes,
  gaps,
  selectedId,
  live,
  timezone,
  open,
}: {
  episodes: { bus: Bus; value: RunSchemas["Episode"] }[];
  gaps: { bus: Bus; intervals: Interval[] }[];
  selectedId: string | null;
  live: boolean;
  timezone?: string;
  open: (id: string, selection: EventSelection) => void;
}) {
  const entries = [
    ...episodes.map(({ bus, value }) => ({
      bus,
      at: Date.parse(value.started_at),
      selection: { kind: "episode" as const, id: value.event_id },
    })),
    ...gaps.flatMap(({ bus, intervals }) =>
      intervals.map((interval) => ({
        bus,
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
      {entries.map(({ bus, at, selection }) => (
        <button
          className={classes.Row}
          key={JSON.stringify([
            bus.run_trip_id,
            selection.kind,
            selection.kind === "episode"
              ? selection.id
              : selection.interval.from,
          ])}
          onClick={() => open(bus.run_trip_id, selection)}
        >
          <i data-tone={selection.kind === "episode" ? "deviation" : "gap"} />
          <span>
            <strong>
              {selection.kind === "episode" ? "Сход с трассы" : "Потеря GPS"}
            </strong>
            <small>
              {bus.bus_id} · {time.format(at)}
            </small>
          </span>
        </button>
      ))}
    </section>
  );
}
