import {
  Alert,
  Anchor,
  Button,
  Group,
  Modal,
  Paper,
  Stack,
  Switch,
  Text,
  Title,
} from "@mantine/core";
import { type ReactNode, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { parameterProblem, type Motion, type Rules } from "../domain/settings";
import type { RepeatSource } from "../model/use-run-scenario";
import { useManageRun } from "../model/use-manage-run";
import type { useTripChoices } from "../model/use-trip-choices";
import { AssignmentEditor } from "./assignments";
import { ScenarioFields } from "./scenario-fields";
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
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const [assigning, setAssigning] = useState(false);
  const [parameters, setParameters] = useState<{
    section: "motion" | "rules";
    motion: Motion;
    rules: Rules;
  } | null>(null);
  const error =
    parameters && parameterProblem(parameters.motion, parameters.rules);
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
        <Group gap={4}>
          <Button
            component={Link}
            to={source ? routes.archiveFor(source.run_id) : routes.archive}
            variant="default"
            size="xs"
          >
            Назад
          </Button>
          {toggle}
        </Group>
      </Group>
      <Group justify="space-between">
        <Text fw={700}>Маршруты и рейсы</Text>
        <Button size="xs" variant="default" onClick={() => setAssigning(true)}>
          Выбрать маршруты
        </Button>
      </Group>
      {buses.map((bus) => {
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
              Рейс {bus.assignment.trip_id} ·{" "}
              {trip &&
                new Date(trip.departure_at).toLocaleTimeString("ru-RU", {
                  timeZone: trip.timezone,
                  hour: "2-digit",
                  minute: "2-digit",
                })}{" "}
              · автобус {bus.assignment.bus_id}
            </Text>
          </Paper>
        );
      })}
      <Group justify="space-between">
        <Text fw={700}>Параметры движения</Text>
        <Button
          size="xs"
          variant="default"
          onClick={() => setParameters({ section: "motion", motion, rules })}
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
        label="Случайные события в каждом прогоне"
        checked={scenario.draft.randomEvents}
        onChange={(event) =>
          scenario.apply({ randomEvents: event.currentTarget.checked })
        }
      />
      <ScenarioFields model={scenario} />
      <Group justify="space-between">
        <Text fw={700}>Правила проверки</Text>
        <Button
          size="xs"
          variant="default"
          onClick={() => setParameters({ section: "rules", motion, rules })}
        >
          Изменить правила
        </Button>
      </Group>
      <Text size="sm">
        Допуск маршрута {rules.route_tolerance_m} м · расписание −
        {rules.early_tolerance_s} / +{rules.late_tolerance_s} с · подтверждено ≥{" "}
        {+(rules.min_confirmed_fraction * 100).toFixed(2)}%
      </Text>
      <QueryStatus
        query={model.activeRuns}
        source="Активные прогоны"
        loading="Проверяем активные прогоны…"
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
      {model.run && (
        <Stack gap="xs">
          <Text size="sm">
            {model.canStop
              ? "Завершите активный прогон, чтобы запустить новый. Черновик сохранится."
              : "Последний прогон"}{" "}
            · {model.run.run_id}
          </Text>
          <Group>
            {model.canStop && (
              <>
                <Anchor component={Link} to={routes.liveFor(model.run.run_id)}>
                  Открыть эфир
                </Anchor>
                <StopRun key={model.run.run_id} runId={model.run.run_id} />
              </>
            )}
            <Anchor component={Link} to={routes.summaryFor(model.run.run_id)}>
              Сводка прогона
            </Anchor>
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
        title={
          parameters?.section === "motion"
            ? "Параметры движения"
            : "Правила проверки"
        }
      >
        {parameters && (
          <Stack>
            {parameters.section === "motion" ? (
              <MotionFields
                expanded
                value={parameters.motion}
                onChange={(motion) => setParameters({ ...parameters, motion })}
              />
            ) : (
              <RulesFields
                expanded
                value={parameters.rules}
                onChange={(rules) => setParameters({ ...parameters, rules })}
              />
            )}
            {error && <Text size="sm">{error}</Text>}
            <Group justify="end">
              <Button variant="default" onClick={() => setParameters(null)}>
                Отмена
              </Button>
              <Button
                disabled={!!error}
                onClick={() => {
                  scenario.apply({
                    motion: parameters.motion,
                    rules: parameters.rules,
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
