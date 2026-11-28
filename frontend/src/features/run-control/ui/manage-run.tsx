import {
  Alert,
  Anchor,
  Button,
  Fieldset,
  Group,
  Stack,
  Switch,
  Text,
} from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { useManageRun } from "../model/use-manage-run";
import type { useTripChoices } from "../model/use-trip-choices";
import { AssignmentFields, CatalogStatus } from "./assignment-fields";
import { ScenarioFields } from "./scenario-fields";
import { MotionFields, RulesFields } from "./settings-fields";

const states = {
  running: "Идёт симуляция",
  completed: "Завершён",
  failed: "Завершился с ошибкой",
  stopped: "Остановлен",
};
export function ManageRun({
  catalog,
}: {
  catalog: ReturnType<typeof useTripChoices>;
}) {
  const model = useManageRun();
  return (
    <Stack>
      {model.runId && (
        <Fieldset legend="Текущий прогон">
          <Stack gap="xs">
            <Text>ID · {model.runId}</Text>
            {model.run && (
              <>
                <Text role="status">{states[model.run.state]}</Text>
                <Anchor component={Link} to={routes.summaryFor(model.runId)}>
                  Сводка прогона
                </Anchor>
                {model.run.state !== "running" &&
                  model.run.assignments.map((a) => (
                    <Anchor
                      key={a.run_trip_id}
                      component={Link}
                      to={routes.reportFor(a.run_id, a.run_trip_id)}
                    >
                      Отчёт по рейсу {a.trip_id} · {a.bus_id}
                      {a.lap ? ` · круг ${a.lap}` : ""}
                    </Anchor>
                  ))}
              </>
            )}
            {model.canStop || model.stopping ? (
              <Button
                color="red"
                loading={model.stopping}
                onClick={() => void model.finishRun()}
              >
                Остановить прогон
              </Button>
            ) : null}
            {model.statusError && (
              <Alert color="red" role="alert">
                {model.statusError}{" "}
                <Button variant="subtle" onClick={() => void model.refresh()}>
                  Обновить состояние
                </Button>
              </Alert>
            )}
          </Stack>
        </Fieldset>
      )}
      {model.error && (
        <Alert role="alert" color="red">
          {model.error}
        </Alert>
      )}
      <Text fw={600}>Назначения · автобусов {model.scenario.rows.length}</Text>
      <Switch
        label="Случайные события в каждом прогоне"
        checked={model.randomEvents}
        onChange={(event) => model.setRandomEvents(event.currentTarget.checked)}
      />
      <CatalogStatus catalog={catalog} />
      {model.scenario.rows.map((bus, index) => (
        <Fieldset key={bus.id} legend={"Автобус " + (index + 1)}>
          <AssignmentFields
            assignment={bus.assignment}
            onChange={(v) => model.scenario.setAssignment(bus.id, v)}
            catalog={catalog}
            allowRepeat
          />
          <ScenarioFields bus={bus} model={model.scenario} />
          {model.scenario.rows.length > 1 && (
            <Button
              variant="subtle"
              size="compact-sm"
              onClick={() => model.scenario.removeBus(bus.id)}
            >
              Убрать автобус
            </Button>
          )}
        </Fieldset>
      ))}
      <Group>
        <Button variant="light" onClick={model.scenario.addBus}>
          Добавить автобус
        </Button>
      </Group>
      <MotionFields value={model.motion} onChange={model.setMotion} />
      <RulesFields value={model.rules} onChange={model.setRules} />
      {model.problem && <Text size="sm">{model.problem}</Text>}
      <Button
        loading={model.starting}
        disabled={!model.canStart}
        onClick={() => void model.startRun()}
      >
        Запустить прогон
      </Button>
    </Stack>
  );
}
