import { Alert, Anchor, Button, Card, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { Link } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { useRepeatRun } from "./use-repeat-run";
import { kinds, states, sources } from "./use-run-archive";

const rules: Record<keyof RunSchemas["Rules"], string> = {
  route_tolerance_m: "Допуск маршрута, м",
  stop_radius_m: "Радиус остановки, м",
  max_gps_gap_s: "Допустимый разрыв GPS, с",
  early_tolerance_s: "Допуск опережения, с",
  late_tolerance_s: "Допуск опоздания, с",
  min_confirmed_fraction: "Минимальная доля подтверждённых остановок",
  fail_on_deviation: "Незачёт при сходе",
  fail_on_schedule_violation: "Незачёт при нарушении расписания",
  match_tolerance_s: "Допуск сопоставления, с",
};
function scenarioParameters(event: RunSchemas["ScenarioEvent"]): string {
  switch (event.kind) {
    case "early":
      return `Посещение ${event.visit_id}, на ${event.advance_s} с раньше`;
    case "late":
      return `Посещение ${event.visit_id}, на ${event.delay_s} с позже`;
    case "detour":
      return "exit_node_id" in event
        ? `От узла ${event.exit_node_id} до узла ${event.rejoin_node_id}`
        : "Объезд по сохранённой дорожной сети";
    case "gps_outlier":
      return `Через ${event.offset_s} с, смещение ${event.offset_m} м`;
    default: {
      const interval = `Через ${event.offset_s} с, длительность ${event.duration_s} с`;
      if (event.kind === "traffic")
        return `${interval}, коэффициент скорости ${event.speed_factor}`;
      if (event.kind === "gps_noise")
        return `${interval}, смещение до ${event.max_offset_m} м`;
      return interval;
    }
  }
}

export function ArchiveEntry({ run }: { run: RunSchemas["RunSummary"] }) {
  const [open, setOpen] = useState(false);
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    { params: { path: { run_id: run.run_id } } },
    { enabled: open },
  );
  const manualEvents = detail.data?.settings?.scenario ?? [];
  const generatedEvents = detail.data?.generated_scenario ?? [];
  const repeat = useRepeatRun(run);
  return (
    <Card withBorder>
      <Stack gap="xs">
        <Text fw={600}>
          {new Date(run.created_at).toLocaleString("ru-RU")} ·{" "}
          {sources[run.source]}
        </Text>
        <Text size="sm">
          {states[run.state]} · Маршруты {run.route_ids.join(", ")} · Автобусов{" "}
          {run.bus_count}
        </Text>
        <Text size="xs" c="dimmed">
          {run.run_id}
        </Text>
        <Anchor
          component={Link}
          to={
            run.state === "running"
              ? routes.liveFor(run.run_id)
              : routes.recordingFor(run.run_id)
          }
        >
          {run.state === "running"
            ? "Открыть эфир на карте"
            : "Открыть запись на карте"}
        </Anchor>
        <Button
          variant="light"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? "Скрыть подробности" : "Правила, события и рейсы"}
        </Button>
        {open && (
          <>
            {detail.isPending && (
              <Text role="status">Загружаем подробности…</Text>
            )}
            {detail.isError && (
              <Alert color="red">
                Не удалось загрузить подробности.{" "}
                <Button variant="subtle" onClick={() => void detail.refetch()}>
                  Повторить
                </Button>
              </Alert>
            )}
            {detail.data && (
              <>
                <Text fw={600}>Правила проверки</Text>
                {Object.entries(detail.data.rules).map(([key, value]) => (
                  <Text size="sm" key={key}>
                    {rules[key as keyof typeof rules]} ·{" "}
                    {typeof value === "boolean"
                      ? value
                        ? "Да"
                        : "Нет"
                      : value}
                  </Text>
                ))}
                <Text fw={600}>События сценария</Text>
                {manualEvents.map((event) => (
                  <Text size="sm" key={event.scenario_id}>
                    {kinds[event.kind]} · автобус {event.bus_id} ·{" "}
                    {scenarioParameters(event)}
                  </Text>
                ))}
                {generatedEvents.map((event) => (
                  <Text size="sm" key={event.scenario_id}>
                    {kinds[event.kind]} · автобус {event.bus_id} ·{" "}
                    {scenarioParameters(event)} · случайное событие
                  </Text>
                ))}
                {!manualEvents.length && !generatedEvents.length && (
                  <Text size="sm">Событий сценария нет.</Text>
                )}
                <Anchor component={Link} to={routes.summaryFor(run.run_id)}>
                  Сводка и обнаруженные события
                </Anchor>
                {detail.data.assignments.map((trip) => (
                  <Anchor
                    key={trip.run_trip_id}
                    component={Link}
                    to={routes.reportFor(run.run_id, trip.run_trip_id)}
                  >
                    Результат рейса {trip.trip_id} · автобус {trip.bus_id}
                  </Anchor>
                ))}
              </>
            )}
          </>
        )}
        {repeat.unavailable ? (
          <Text size="sm">{repeat.unavailable}</Text>
        ) : (
          <Button loading={repeat.pending} onClick={repeat.repeat}>
            Повторить симуляцию
          </Button>
        )}
        {repeat.error && <Alert color="red">{repeat.error}</Alert>}
        {repeat.newRunId && (
          <Anchor component={Link} to={routes.liveFor(repeat.newRunId)}>
            Открыть новый прогон {repeat.newRunId}
          </Anchor>
        )}
      </Stack>
    </Card>
  );
}
