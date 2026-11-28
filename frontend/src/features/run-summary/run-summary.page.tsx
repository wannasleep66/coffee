import {
  Alert,
  Anchor,
  Button,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { RunExport } from "@/features/run-export";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";

const eventNames = {
  deviation: "Сход с маршрута",
  early: "Ранний проезд",
  late: "Опоздание",
  missed_stop: "Пропуск остановки",
  gps_gap: "Потеря GPS",
};

const timeFormat = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "long",
});

function Timestamp({ value }: { value: string }) {
  return <time dateTime={value}>{timeFormat.format(new Date(value))}</time>;
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <Paper withBorder p="xs">
      <Text component="dt" size="sm">
        {label}
      </Text>
      <Text component="dd" m={0} fw={600} size="xl">
        {value}
      </Text>
    </Paper>
  );
}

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
  const snapshot = live.data;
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
      {snapshot && (
        <>
          <Text>
            Время симуляции ·{" "}
            <Timestamp value={snapshot.summary.simulation_at} />
          </Text>
          <SimpleGrid component="dl" cols={2} spacing="xs" m={0}>
            <Metric
              label="Автобусы на линии"
              value={snapshot.summary.buses_on_line}
            />
            <Metric
              label="Открытые сходы"
              value={snapshot.summary.open_deviations}
            />
            <Metric label="Зачтено рейсов" value={snapshot.summary.passed} />
            <Metric label="Не зачтено рейсов" value={snapshot.summary.failed} />
          </SimpleGrid>
          {snapshot.open_episodes.length > 0 && (
            <Stack gap="xs">
              <Title order={3}>Открытые сходы</Title>
              {snapshot.open_episodes.map(({ run_trip_id, episode }) => {
                const bus = snapshot.buses.find(
                  (item) => item.run_trip_id === run_trip_id,
                );
                return (
                  <Anchor
                    component={Link}
                    key={JSON.stringify([run_trip_id, episode.event_id])}
                    to={routes.eventOnMap(runId, run_trip_id, episode)}
                  >
                    {bus
                      ? `Автобус ${bus.bus_id}`
                      : `Выполнение ${run_trip_id}`}{" "}
                    · с <Timestamp value={episode.started_at} />
                  </Anchor>
                );
              })}
            </Stack>
          )}
          <Title order={3}>Последние события</Title>
          {snapshot.summary.recent_events.length === 0 && (
            <Text>Пока нет событий.</Text>
          )}
          {snapshot.summary.recent_events.map((event) => (
            <Anchor
              component={Link}
              key={JSON.stringify([event.run_trip_id, event.event_id])}
              to={routes.eventOnMap(event.run_id, event.run_trip_id, event)}
            >
              {eventNames[event.kind]} · автобус {event.bus_id} ·{" "}
              <Timestamp value={event.started_at} />
            </Anchor>
          ))}
          <RunExport key={runId} runId={runId} assignments={snapshot.buses} />
        </>
      )}
    </Stack>
  );
}
