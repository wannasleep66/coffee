import { Alert, Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { StopVisits } from "./stop-visits";
import { TripTimes } from "./trip-times";
import { TripVerdict } from "./trip-verdict";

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
  const data = report.data;
  return (
    <Stack>
      <Anchor component={Link} to={routes.liveFor(runId, runTripId)}>
        К автобусу на карте
      </Anchor>
      <Title order={2}>Отчёт по рейсу {data?.trip_id}</Title>
      {report.isPending && <Text role="status">Загружаем отчёт…</Text>}
      {report.isError && (
        <Alert color="red" role="alert">
          Отчёт пока недоступен.{" "}
          <Button variant="subtle" onClick={() => void report.refetch()}>
            Повторить
          </Button>
        </Alert>
      )}
      {data && (
        <>
          <Text>
            Автобус {data.bus_id} · маршрут {data.route_id} · выполнение{" "}
            {data.run_trip_id}
          </Text>
          <TripVerdict decision={data.decision} state={data.state} />
          <TripTimes report={data} />
          <StopVisits stops={data.stops} />
          <Title order={3}>Сходы с маршрута</Title>
          {data.episodes.length === 0 && <Text>Сходов не обнаружено.</Text>}
          {data.episodes.map((episode) => (
            <Anchor
              key={episode.event_id}
              component={Link}
              to={routes.eventOnMap(runId, runTripId, episode)}
            >
              <time dateTime={episode.started_at}>
                {new Date(episode.started_at).toLocaleString("ru-RU")}
              </time>{" "}
              · Максимальное удаление {measure.format(episode.max_distance_m)} м
              {" · "}
              {episodeDuration(episode)} · Открыть начало на карте
            </Anchor>
          ))}
        </>
      )}
    </Stack>
  );
}
