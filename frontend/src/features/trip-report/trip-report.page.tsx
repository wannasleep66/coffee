import { Alert, Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";
import { StopVisits } from "./stop-visits";

export function Component() {
  const { runId = "", runTripId = "" } = useParams();
  const report = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/report",
    { params: { path: { run_id: runId, run_trip_id: runTripId } } },
  );
  const data = report.data;
  return (
    <Stack>
      <Anchor component={Link} to={routes.liveFor(runId, runTripId)}>
        К автобусу на карте
      </Anchor>
      <Title order={2}>Отчёт по рейсу {data?.trip_id ?? runTripId}</Title>
      {report.isPending && <Text role="status">Загружаем отчёт…</Text>}
      {report.isError && (
        <Alert color="red">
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
          <Text>
            По плану · {new Date(data.planned_start).toLocaleString("ru-RU")} —{" "}
            {new Date(data.planned_end).toLocaleString("ru-RU")}
          </Text>
          <Text>
            {data.decision
              ? data.decision.verdict === "pass"
                ? "Рейс зачтён"
                : "Рейс не зачтён"
              : "Вердикт ещё не вынесен"}
          </Text>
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
