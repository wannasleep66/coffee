import { Stack } from "@mantine/core";
import { rqClient } from "@/shared/api/instance";
import { Chevron } from "@/shared/ui/chevron";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { upcomingStops } from "../../domain/upcoming-stops";
import type { Bus } from "../../domain/live-run";
import classes from "../../live-traffic.module.css";

export function BusStops({
  bus,
  replayAt,
  selectStop,
}: {
  bus: Bus;
  replayAt?: number;
  selectStop: (id: string) => void;
}) {
  const params = { path: { run_id: bus.run_id, run_trip_id: bus.run_trip_id } };
  const plan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params },
    { staleTime: Infinity },
  );
  const active = bus.state === "scheduled" || bus.state === "running";
  const report = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/report",
    { params },
    {
      enabled: replayAt === undefined,
      refetchInterval: active ? 5000 : false,
    },
  );
  const upcoming =
    plan.data && (replayAt !== undefined || report.data)
      ? upcomingStops(
          plan.data.visits,
          report.data?.stops.visits ?? [],
          active,
          replayAt,
        )
      : undefined;
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: plan.data?.timezone,
    hour: "2-digit",
    minute: "2-digit",
  });
  return (
    <Stack gap="xs">
      <h2>
        {replayAt === undefined
          ? "Следующие остановки"
          : "Следующие по расписанию"}
      </h2>
      <QueryStatus
        query={plan}
        source="План рейса"
        loading="Загружаем остановки…"
        skeleton={<SkeletonRows />}
        failure="Не удалось загрузить план рейса."
      />
      {replayAt === undefined && (
        <QueryStatus
          query={report}
          source="Посещения"
          loading={plan.data ? "Загружаем посещения…" : undefined}
          skeleton={<SkeletonRows />}
          failure="Не удалось загрузить посещения."
        />
      )}
      {upcoming &&
        (upcoming.length ? (
          <ol className={classes.UpcomingStops}>
            {upcoming.map((visit) => (
              <li key={visit.visit_id}>
                <button
                  type="button"
                  className={classes.Row}
                  onClick={() => selectStop(visit.stop_id)}
                >
                  <span>
                    <strong>{visit.stop_name}</strong>
                    <small>
                      {visit.event === "departure" ? "Отправление" : "Прибытие"}{" "}
                      по плану ·{" "}
                      <time dateTime={visit.planned_at}>
                        {time.format(Date.parse(visit.planned_at))}
                      </time>
                      {visit.source === "estimated" && " · расчётное"}
                    </small>
                  </span>
                  <Chevron direction="right" />
                </button>
              </li>
            ))}
          </ol>
        ) : (
          <p>Предстоящих остановок нет.</p>
        ))}
    </Stack>
  );
}
