import { Alert, Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";

const eventNames = {
  deviation: "Сход с маршрута",
  early: "Ранний проезд",
  late: "Опоздание",
  missed_stop: "Пропуск остановки",
  gps_gap: "Потеря GPS",
};

export function Component() {
  const { runId = "" } = useParams();
  const live = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/live",
    {
      params: { path: { run_id: runId } },
    },
    {
      refetchInterval: (query) =>
        query.state.data?.summary.state === "running" ? 5000 : false,
    },
  );
  const summary = live.data?.summary;
  return (
    <Stack>
      <Title order={2}>Сводка прогона {runId}</Title>
      <Anchor component={Link} to={routes.liveFor(runId)}>
        Карта прогона
      </Anchor>
      {live.isPending && <Text role="status">Загружаем сводку…</Text>}
      {live.isError && (
        <Alert color="red" role="alert">
          Не удалось загрузить сводку.{" "}
          <Button variant="subtle" onClick={() => void live.refetch()}>
            Повторить
          </Button>
        </Alert>
      )}
      {summary && (
        <>
          <Text>
            На линии · {summary.buses_on_line} · Открытые сходы ·{" "}
            {summary.open_deviations}
          </Text>
          <Title order={3}>Последние события</Title>
          {summary.recent_events.length === 0 && <Text>Пока нет событий.</Text>}
          {summary.recent_events.map((event) => (
            <Anchor
              component={Link}
              key={JSON.stringify([event.run_trip_id, event.event_id])}
              to={routes.eventOnMap(event.run_id, event.run_trip_id, event)}
            >
              {eventNames[event.kind]} · автобус {event.bus_id} ·{" "}
              {new Date(event.started_at).toLocaleString("ru-RU")}
            </Anchor>
          ))}
        </>
      )}
    </Stack>
  );
}
