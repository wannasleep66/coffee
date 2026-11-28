import { Skeleton, Stack, Title, Text } from "@mantine/core";
import { Link } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { DistanceChart } from "./distance-chart";
import { ScheduleChart } from "./schedule-chart";
import classes from "../analytics.module.css";

export function TripAnalytics({ trip }: { trip: RunSchemas["AnalyticsTrip"] }) {
  const params = {
    path: { run_id: trip.run_id, run_trip_id: trip.run_trip_id },
  };
  const series = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/series",
    { params },
    { refetchInterval: 5000 },
  );
  const report = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/report",
    { params },
  );
  const plan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params },
    { staleTime: Infinity },
  );
  return (
    <Stack gap="sm">
      <QueryStatus
        query={series}
        source="Графики"
        loading="Загружаем графики…"
        skeleton={
          <div className={classes.Charts}>
            {["Расстояние до трассы", "Отклонения по расписанию"].map(
              (title) => (
                <section key={title}>
                  <Stack gap="xs">
                    <Title order={3} size="h5">
                      {title}
                    </Title>
                    <Skeleton height={16} width="65%" />
                    <Skeleton height={142} />
                  </Stack>
                </section>
              ),
            )}
          </div>
        }
        failure="Не удалось загрузить графики."
      />
      <QueryStatus
        query={report}
        source="Правила рейса"
        failure="Не удалось загрузить допуски расписания."
      />
      <QueryStatus
        query={plan}
        source="План рейса"
        failure="Не удалось загрузить названия остановок."
      />
      {series.data && (
        <div className={classes.Charts}>
          <section>
            <DistanceChart chart={series.data} timezone={plan.data?.timezone} />
          </section>
          <section>
            <ScheduleChart
              visits={series.data.visits}
              rules={report.data?.rules}
              names={
                new Map(plan.data?.visits.map((v) => [v.visit_id, v.stop_name]))
              }
            />
          </section>
        </div>
      )}
      <Link
        className={classes.Report}
        to={routes.reportFor(trip.run_id, trip.run_trip_id)}
      >
        <strong>Открыть исходный рейс</strong>
        <Text size="sm">
          Рейс {trip.trip_id} · автобус {trip.bus_id} · прогон {trip.run_id}
        </Text>
      </Link>
    </Stack>
  );
}
