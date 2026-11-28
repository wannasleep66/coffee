import { RunExport } from "@/features/run-export";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import {
  Skeleton,
  Anchor,
  Button,
  Group,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { StopVisits } from "./stop-visits";
import { TripTimes } from "./trip-times";
import { TripVerdict } from "./trip-verdict";

import classes from "./trip-report.module.css";

const measure = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });

function episodeDuration(episode: RunSchemas["Episode"]) {
  if (episode.ended_at === null) return "Продолжается";
  const seconds =
    episode.duration_s ??
    (Date.parse(episode.ended_at) - Date.parse(episode.started_at)) / 1000;
  return `Длительность ${measure.format(seconds)} с`;
}

export function Component() {
  const { runId = "", runTripId = "" } = useParams();
  const report = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/report",
    { params: { path: { run_id: runId, run_trip_id: runTripId } } },
    {
      refetchInterval: ({ state: { data } }) =>
        data?.state === "scheduled" || data?.state === "running" ? 5000 : false,
    },
  );
  const plan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params: { path: { run_id: runId, run_trip_id: runTripId } } },
    { staleTime: Infinity },
  );
  const data = report.data;
  const stopNames = new Map(
    plan.data?.visits.map((v) => [v.visit_id, v.stop_name]),
  );
  return (
    <Stack gap="sm" data-trip-report>
      <Group wrap="nowrap" align="start" justify="space-between">
        <Title order={1} size="h3">
          {data
            ? `Рейс ${data.trip_id} · автобус ${data.bus_id}`
            : "Отчёт по рейсу"}
        </Title>
        <Button
          component={Link}
          variant="default"
          size="xs"
          to={routes.archive}
        >
          К прогонам
        </Button>
      </Group>
      <QueryStatus
        query={report}
        source="Отчёт"
        loading="Загружаем отчёт…"
        skeleton={
          <Stack gap="sm">
            <Skeleton height={24} width="80%" />
            <Skeleton width={126} height={36} />
            <Skeleton height={96} />
            <SkeletonRows count={3} height={36} />
          </Stack>
        }
        failure="Отчёт пока недоступен."
      />
      {data && (
        <>
          <Text>
            Прогон {data.run_id} · маршрут {data.route_id} · выполнение{" "}
            {data.run_trip_id}
          </Text>
          <RunExport key={data.run_id} runId={data.run_id} />
          <TripVerdict
            decision={data.decision}
            state={data.state}
            report={data}
          />
          <TripTimes report={data} timezone={plan.data?.timezone} />

          <Title order={3}>Сходы с маршрута</Title>
          {data.episodes.length === 0 && <Text>Сходов не обнаружено.</Text>}
          {data.episodes.map((episode) => (
            <Anchor
              key={episode.event_id}
              className={classes.Episode}
              component={Link}
              to={routes.eventOnMap(runId, runTripId, episode)}
            >
              {stopNames.get(episode.from_visit_id) ?? episode.from_visit_id} →{" "}
              {stopNames.get(episode.to_visit_id) ?? episode.to_visit_id} ·{" "}
              <time dateTime={episode.started_at}>
                {new Date(episode.started_at).toLocaleString("ru-RU", {
                  timeZone: plan.data?.timezone,
                })}
              </time>{" "}
              · Максимальное удаление {measure.format(episode.max_distance_m)} м
              {" · "}
              {episodeDuration(episode)} · Открыть начало на карте
            </Anchor>
          ))}
          <QueryStatus
            query={plan}
            source="План рейса"
            failure="Названия остановок недоступны."
          />
          <StopVisits
            showFraction={!data.decision}
            stops={data.stops}
            rules={data.rules}
            plan={plan.data}
          />
          <Anchor component={Link} to={routes.recordingFor(runId, runTripId)}>
            Открыть запись рейса
          </Anchor>
          {data.state === "running" && (
            <Anchor component={Link} to={routes.liveFor(runId, runTripId)}>
              К автобусу в эфире
            </Anchor>
          )}
        </>
      )}
    </Stack>
  );
}
