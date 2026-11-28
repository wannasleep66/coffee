import { QueryStatus } from "@/shared/ui/query-status";
import {
  Button,
  Checkbox,
  Fieldset,
  NativeSelect,
  Select,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import type { EventKind, ScenarioEvent } from "../domain/scenario";
import type { useRunScenario } from "../model/use-run-scenario";

const labels = {
  traffic: "Пробка",
  early: "Опережение",
  late: "Опоздание",
  detour: "Объезд",
  gps_loss: "Потеря сигнала GPS",
  gps_noise: "Шум GPS",
  gps_outlier: "Выброс координат",
} satisfies Record<EventKind, string>;
type Scenario = ReturnType<typeof useRunScenario>;
type Bus = Scenario["rows"][number];

function NumberField({
  label,
  value,
  change,
}: {
  label: string;
  value: number;
  change: (n: number) => void;
}) {
  return (
    <TextInput
      type="number"
      step="any"
      label={label}
      value={Number.isFinite(value) ? value : ""}
      onChange={(e) => change(e.currentTarget.valueAsNumber)}
    />
  );
}

function EventFields({
  event,
  visits,
  change,
}: {
  event: ScenarioEvent;
  visits: Bus["visits"];
  change: (event: ScenarioEvent) => void;
}) {
  return (
    <>
      {"offset_s" in event && (
        <NumberField
          label="От начала движения, с"
          value={event.offset_s}
          change={(offset_s) => change({ ...event, offset_s })}
        />
      )}
      {"duration_s" in event && (
        <NumberField
          label="Длительность, с"
          value={event.duration_s}
          change={(duration_s) => change({ ...event, duration_s })}
        />
      )}
      {event.kind === "traffic" && (
        <NumberField
          label="Коэффициент скорости"
          value={event.speed_factor}
          change={(speed_factor) => change({ ...event, speed_factor })}
        />
      )}
      {"visit_id" in event && (
        <Select
          label="Посещение остановки"
          searchable
          data={visits.map((v) => ({
            value: v.visit_id,
            label: v.position + " · " + v.stop_name + " · " + v.visit_id,
          }))}
          value={event.visit_id || null}
          onChange={(v) => change({ ...event, visit_id: v ?? "" })}
        />
      )}
      {event.kind === "early" && (
        <NumberField
          label="Опережение, с"
          value={event.advance_s}
          change={(advance_s) => change({ ...event, advance_s })}
        />
      )}
      {event.kind === "late" && (
        <NumberField
          label="Опоздание, с"
          value={event.delay_s}
          change={(delay_s) => change({ ...event, delay_s })}
        />
      )}
      {event.kind === "gps_noise" && (
        <NumberField
          label="Максимальное смещение, м"
          value={event.max_offset_m}
          change={(max_offset_m) => change({ ...event, max_offset_m })}
        />
      )}
      {event.kind === "gps_outlier" && (
        <NumberField
          label="Смещение, м"
          value={event.offset_m}
          change={(offset_m) => change({ ...event, offset_m })}
        />
      )}
      {event.kind === "detour" && (
        <>
          <Checkbox
            label="Указать узлы объезда вручную"
            description="По умолчанию объезд подбирается по дорожной сети направления."
            checked={"exit_node_id" in event}
            onChange={(e) =>
              change(
                e.currentTarget.checked
                  ? { ...event, exit_node_id: NaN, rejoin_node_id: NaN }
                  : { kind: "detour", scenario_id: event.scenario_id },
              )
            }
          />
          {"exit_node_id" in event && (
            <>
              <NumberField
                label="ID узла съезда"
                value={event.exit_node_id}
                change={(exit_node_id) => change({ ...event, exit_node_id })}
              />
              <NumberField
                label="ID узла возврата"
                value={event.rejoin_node_id}
                change={(rejoin_node_id) =>
                  change({ ...event, rejoin_node_id })
                }
              />
            </>
          )}
        </>
      )}
    </>
  );
}

export function ScenarioFields({ bus, model }: { bus: Bus; model: Scenario }) {
  return (
    <Stack gap="xs">
      <NativeSelect
        label="Добавить событие"
        value=""
        onChange={(e) => {
          const kind = e.currentTarget.value;
          if (Object.hasOwn(labels, kind))
            model.addEvent(bus.id, kind as EventKind);
        }}
      >
        <option value="">Выберите событие</option>
        {Object.entries(labels).map(([kind, label]) => (
          <option key={kind} value={kind}>
            {label}
          </option>
        ))}
      </NativeSelect>
      {bus.events.map(({ event, problem }) => (
        <Fieldset key={event.scenario_id} legend={labels[event.kind]}>
          <Stack gap="xs">
            <EventFields
              event={event}
              visits={bus.visits}
              change={(v) => model.updateEvent(bus.id, v)}
            />
            {problem && (
              <Text size="sm" role="status">
                {problem}
              </Text>
            )}
            <Button
              variant="subtle"
              size="compact-sm"
              onClick={() => model.removeEvent(bus.id, event.scenario_id)}
            >
              Убрать событие
            </Button>
          </Stack>
        </Fieldset>
      ))}
      {bus.plan && (
        <QueryStatus
          query={bus.plan}
          source="Посещения рейса"
          loading="Загружаем посещения рейса…"
          failure="Не удалось загрузить посещения рейса."
        />
      )}
      {bus.refreshVersion && (
        <Button variant="subtle" onClick={() => void bus.refreshVersion?.()}>
          Загрузить посещения ещё раз
        </Button>
      )}
    </Stack>
  );
}
