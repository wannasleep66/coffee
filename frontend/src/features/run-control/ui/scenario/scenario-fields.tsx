import { Chevron } from "@/shared/ui/chevron";
import { CollapsibleList } from "@/shared/ui/collapsible-list";
import { QueryStatus } from "@/shared/ui/query-status";
import {
  Button,
  Checkbox,
  Group,
  Modal,
  Select,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useState } from "react";
import {
  newEvent,
  eventLabels as labels,
  eventProblem,
  describeEvent,
  type EventKind,
  type ScenarioEvent,
} from "../../domain/scenario";
import type { useRunScenario } from "../../model/use-run-scenario";

import classes from "../manage-run.module.css";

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

export function ScenarioFields({ model }: { model: Scenario }) {
  const [choosing, setChoosing] = useState(false);
  const [editing, setEditing] = useState<{
    busId: string;
    event: ScenarioEvent;
    existing: boolean;
  } | null>(null);
  const bus = model.rows.find((row) => row.id === editing?.busId);
  const problem =
    editing && bus && eventProblem(editing.event, bus.visits, bus.events);
  function choose(kind: EventKind) {
    setChoosing(false);
    setEditing({
      busId: model.rows[0].id,
      event: newEvent(
        kind,
        crypto.getRandomValues(new Uint32Array(4)).join("-"),
      ),
      existing: false,
    });
  }
  return (
    <>
      <CollapsibleList
        title="События сценария"
        countSeparator=" "
        count={model.settings.scenario.length}
        actions={
          <Button
            variant="default"
            size="xs"
            disabled={!model.rows.length}
            onClick={() => setChoosing(true)}
          >
            Добавить событие
          </Button>
        }
      >
        {() =>
          model.rows.flatMap((row) =>
            row.events.map((event) => (
              <Button
                key={event.scenario_id}
                className={classes.Row}
                variant="default"
                justify="start"
                h="auto"
                py="xs"
                styles={{
                  label: {
                    display: "block",
                    whiteSpace: "normal",
                    textAlign: "left",
                  },
                }}
                onClick={() =>
                  setEditing({ busId: row.id, event, existing: true })
                }
              >
                {labels[event.kind]}
                <Text size="xs" c="dimmed">
                  Автобус {row.assignment.bus_id} · {describeEvent(event)}
                </Text>
              </Button>
            )),
          )
        }
      </CollapsibleList>
      <Modal
        size={500}
        radius={16}
        padding="lg"
        styles={{ title: { fontWeight: 700, fontSize: "1.25rem" } }}
        opened={choosing || !!editing}
        centered
        onClose={() => {
          setChoosing(false);
          setEditing(null);
        }}
        title={editing ? labels[editing.event.kind] : "Добавить событие"}
      >
        {choosing && (
          <Stack gap="xs">
            {(["Движение", "GPS"] as const).map((group) => (
              <Stack key={group} gap="xs">
                <Text fw={700}>{group}</Text>
                {(Object.keys(labels) as EventKind[])
                  .filter(
                    (kind) => kind.startsWith("gps_") === (group === "GPS"),
                  )
                  .map((kind) => (
                    <Button
                      key={kind}
                      variant="default"
                      justify="space-between"
                      className={classes.Row}
                      rightSection={<Chevron direction="right" />}
                      onClick={() => choose(kind)}
                    >
                      {labels[kind]}
                    </Button>
                  ))}
              </Stack>
            ))}
          </Stack>
        )}
        {editing && bus && (
          <Stack>
            <Select
              label="Автобус · рейс"
              allowDeselect={false}
              value={bus.id}
              data={model.rows.map((row) => ({
                value: row.id,
                label: row.assignment.bus_id + " · " + row.assignment.trip_id,
              }))}
              onChange={(id) => id && setEditing({ ...editing, busId: id })}
            />
            <EventFields
              event={editing.event}
              visits={bus.visits}
              change={(event) => setEditing({ ...editing, event })}
            />
            {"visit_id" in editing.event && (
              <QueryStatus
                query={bus.plan}
                source="Посещения рейса"
                loading="Загружаем посещения…"
                failure="Не удалось загрузить посещения."
              />
            )}
            {problem && (
              <Text size="sm" role="status">
                {problem}
              </Text>
            )}
            <Group justify="flex-end">
              {editing.existing && (
                <Button
                  variant="subtle"
                  color="red"
                  onClick={() => {
                    model.removeEvent(editing.event.scenario_id);
                    setEditing(null);
                  }}
                >
                  Удалить
                </Button>
              )}
              <Button
                variant="default"
                onClick={() => {
                  setChoosing(!editing.existing);
                  setEditing(null);
                }}
              >
                {editing.existing ? "Отмена" : "Назад"}
              </Button>
              <Button
                disabled={!!problem}
                onClick={() => {
                  model.saveEvent(bus.id, editing.event);
                  setEditing(null);
                }}
              >
                {editing.existing ? "Сохранить" : "Добавить в сценарий"}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </>
  );
}
