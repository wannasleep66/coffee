import { Button } from "@mantine/core";
import { Link } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import type { Bus } from "../../domain/live-run";
import type { Interval } from "../../domain/signal-gaps";
import classes from "../../live-traffic.module.css";

export function EventCard({
  bus,
  episode,
  gap,
  now,
  timezone,
  threshold,
}: {
  bus: Bus;
  episode?: RunSchemas["Episode"];
  gap?: Interval;
  now: number;
  timezone?: string;
  threshold?: number;
}) {
  const plan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params: { path: { run_id: bus.run_id, run_trip_id: bus.run_trip_id } } },
    { staleTime: Infinity },
  );
  const name = (id: string) =>
    plan.data?.visits.find((v) => v.visit_id === id)?.stop_name ?? id;
  const time = (at: string | number) =>
    new Date(at).toLocaleTimeString("ru-RU", {
      timeZone: plan.data?.timezone ?? timezone,
    });
  const seconds = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });
  return (
    <section
      aria-label={episode ? "Карточка схода" : "Карточка потери GPS"}
      className={classes.Event}
    >
      <small>
        Рейс {bus.trip_id} · автобус {bus.bus_id}
      </small>
      {episode && (
        <>
          <strong data-tone="deviation">
            {episode.ended_at ? "Завершён" : "Продолжается"}
          </strong>
          <dl className={classes.Facts}>
            <dt>Участок</dt>
            <dd>
              {name(episode.from_visit_id)} → {name(episode.to_visit_id)}
            </dd>
            <dt>Выход</dt>
            <dd>{time(episode.started_at)}</dd>
            <dt>
              {episode.end_reason === "returned" ? "Возврат" : "Окончание"}
            </dt>
            <dd>
              {episode.ended_at ? time(episode.ended_at) : "Продолжается"}
            </dd>
            <dt>Длительность</dt>
            <dd>
              {seconds.format(
                episode.duration_s ??
                  Math.max(
                    0,
                    ((episode.ended_at ? Date.parse(episode.ended_at) : now) -
                      Date.parse(episode.started_at)) /
                      1000,
                  ),
              )}{" "}
              с
            </dd>
            <dt>Макс. удаление</dt>
            <dd>
              {seconds.format(episode.max_distance_m)} м
              {threshold != null && " · порог " + threshold + " м"}
            </dd>
          </dl>
        </>
      )}
      {gap && (
        <>
          <strong data-tone="gap">Нет достоверных наблюдений</strong>
          <dl className={classes.Facts}>
            <dt>Участок без GPS</dt>
            <dd>
              {time(gap.from)} – {time(gap.to)}
            </dd>
            <dt>Длительность</dt>
            <dd>{seconds.format((gap.to - gap.from) / 1000)} с</dd>
          </dl>
        </>
      )}
      <Button
        component={Link}
        to={routes.reportFor(bus.run_id, bus.run_trip_id)}
        size="xs"
      >
        Отчёт по рейсу
      </Button>
    </section>
  );
}
