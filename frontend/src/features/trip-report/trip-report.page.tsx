import { Alert, Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";
import { StopVisits } from "./stop-visits";
import { TripTimes } from "./trip-times";
import { TripVerdict } from "./trip-verdict";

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
              Сход {new Date(episode.started_at).toLocaleString("ru-RU")} ·{" "}
              {episode.max_distance_m} м · Открыть начало на карте
            </Anchor>
          ))}
        </>
      )}
    </Stack>
  );
}
