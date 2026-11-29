import { LiveMapButton } from "@/features/map";
import { CollapsibleList } from "@/shared/ui/collapsible-list";
import {
  Alert,
  Button,
  Group,
  Modal,
  Paper,
  Stack,
  Switch,
  Text,
  Title,
} from "@mantine/core";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { parameterProblem, type Motion } from "../domain/settings";
import type { RepeatSource } from "../model/use-run-scenario";
import { useManageRun } from "../model/use-manage-run";
import type { useTripChoices } from "../model/use-trip-choices";
import { AssignmentEditor } from "./assignments";
import { ScenarioFields, ScenarioGenerator } from "./scenario";
import { MotionFields, RulesFields } from "./settings-fields";
import classes from "./manage-run.module.css";
import { StopRun } from "./stop-run";

export function ManageRun({
  catalog,
  source,
}: {
  source?: RepeatSource;
  catalog: ReturnType<typeof useTripChoices>;
}) {
  const model = useManageRun(source);
  const { scenario } = model;
  const { buses, motion, rules } = scenario.draft;
  const navigate = useNavigate();
  const [assigning, setAssigning] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [parameters, setParameters] = useState<Motion | null>(null);
  const error = parameters && parameterProblem(parameters, rules);
  const busCounts = new Map<string, number>();
  const departures = scenario.rows.map(({ assignment, plan }) => {
    const trip = catalog.selectedTrip(assignment);
    const preceding = busCounts.get(assignment.trip_id) ?? 0;
    busCounts.set(assignment.trip_id, preceding + 1);
    const departure = scenario.unchanged
      ? plan.data && Date.parse(plan.data.departure_at)
      : trip &&
        Date.parse(trip.departure_at) +
          preceding * trip.direction.headwayMinutes * 60_000;
    if (departure === undefined) return;
    return new Date(departure).toLocaleString("ru-RU", {
      timeZone: plan.data?.timezone ?? trip?.timezone,
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  });
  async function start() {
    const created = await model.startRun();
    if (created)
      void navigate(routes.archive, {
        state: { createdRunId: created.run_id },
      });
  }
  return (
    <Stack gap="sm">
      <Group justify="space-between" align="start" wrap="nowrap">
        <div className={classes.Heading}>
          <Title order={2} size="h3">
            {source ? "Повтор прогона " + source.run_id : "Новый прогон"}
          </Title>
          <Text size="sm" c="dimmed">
            {model.starting
              ? "Сохраняем настройки и ждём подтверждения"
              : source
                ? "Черновик создан из сохранённых настроек"
                : "Подготовка расписания и сценария"}
          </Text>
        </div>
        <Button
          component={Link}
          to={source ? routes.archiveFor(source.run_id) : routes.archive}
          variant="default"
          size="xs"
        >
          Назад
        </Button>
      </Group>
      <CollapsibleList
        title="Автобусы"
        count={buses.length}
        actions={
          <Group gap="xs">
            <Button
              size="xs"
              variant="light"
              onClick={() => setGenerating(true)}
            >
              Сгенерировать сценарий
            </Button>
            <Button
              size="xs"
              variant="default"
              onClick={() => setAssigning(true)}
            >
              Выбрать маршруты
            </Button>
          </Group>
        }
      >
        {() =>
          buses.map((bus, index) => {
            const trip = catalog.selectedTrip(bus.assignment);
            return (
              <Paper key={bus.id} className={classes.Row} p="xs">
                <Text fw={600}>
                  {trip?.direction.routeName ??
                    source?.assignments.find(
                      (a) =>
                        a.trip_id === bus.assignment.trip_id &&
                        a.plan_version === bus.assignment.plan_version,
                    )?.route_id}{" "}
                  {trip &&
                    trip.direction.from_stop_name +
                      " → " +
                      trip.direction.to_stop_name}
                </Text>
                <Text size="sm">
                  Рейс {bus.assignment.trip_id}
                  {departures[index] && ` · выезд ${departures[index]}`} ·
                  автобус {bus.assignment.bus_id}
                </Text>
              </Paper>
            );
          })
        }
      </CollapsibleList>
      <Group justify="space-between">
        <Text fw={700}>Параметры движения</Text>
        <Button
          size="xs"
          variant="default"
          onClick={() => setParameters(motion)}
        >
          Настроить
        </Button>
      </Group>
      <Text size="sm" className={classes.Motion}>
        Автобусов {buses.length} · GPS каждые {motion.gps_interval_s} с · до{" "}
        {+(motion.max_speed_mps * 3.6).toFixed(1)} км/ч · стоянка{" "}
        {motion.dwell_s} с
      </Text>
      <Switch
        label="Дополнительно сгенерировать пробку и GPS-сбой при запуске"
        checked={scenario.draft.randomEvents}
        onChange={(event) =>
          scenario.apply({ randomEvents: event.currentTarget.checked })
        }
      />
      <ScenarioFields model={scenario} />
      <Text fw={700}>Правила проверки</Text>
      <RulesFields
        value={rules}
        onChange={(rules) => scenario.apply({ rules })}
      />
      <QueryStatus
        query={model.activeRuns}
        source="Активные прогоны"
        failure="Не удалось проверить активные прогоны."
      />
      {model.runId && (
        <QueryStatus
          query={model.status}
          source="Текущий прогон"
          loading="Загружаем прогон…"
          failure={model.statusError ?? "Не удалось загрузить прогон."}
        />
      )}
      {model.run && model.canStop && (
        <Stack gap="xs">
          <Text size="sm">
            Завершите активный прогон {model.run.run_id}, чтобы запустить новый.
            Черновик сохранится.
          </Text>
          <Group>
            <LiveMapButton runId={model.run.run_id} />
            <StopRun key={model.run.run_id} runId={model.run.run_id} />
          </Group>
        </Stack>
      )}
      {model.problem && (
        <Text size="sm" role="status">
          {model.problem}
        </Text>
      )}
      {model.error && (
        <Alert color="red" role="alert">
          {model.error}
        </Alert>
      )}
      <Group justify="end">
        <Button
          loading={model.starting}
          disabled={!model.canStart}
          onClick={() => void start()}
        >
          Запустить прогон
        </Button>
      </Group>
      {generating && (
        <ScenarioGenerator
          catalog={catalog}
          hasBuses={!!buses.length}
          close={() => setGenerating(false)}
          apply={(buses) => {
            scenario.apply({ buses, randomEvents: false });
            setGenerating(false);
          }}
        />
      )}
      {assigning && (
        <AssignmentEditor
          buses={buses}
          catalog={catalog}
          close={() => setAssigning(false)}
          save={(buses) => {
            scenario.apply({ buses });
            setAssigning(false);
          }}
        />
      )}
      <Modal
        size={500}
        radius={16}
        padding="lg"
        styles={{ title: { fontWeight: 700, fontSize: "1.25rem" } }}
        opened={!!parameters}
        centered
        onClose={() => setParameters(null)}
        title="Параметры движения"
      >
        {parameters && (
          <Stack>
            <MotionFields value={parameters} onChange={setParameters} />
            {error && <Text size="sm">{error}</Text>}
            <Group justify="end">
              <Button variant="default" onClick={() => setParameters(null)}>
                Отмена
              </Button>
              <Button
                disabled={!!error}
                onClick={() => {
                  scenario.apply({
                    motion: parameters,
                  });
                  setParameters(null);
                }}
              >
                Применить
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}
