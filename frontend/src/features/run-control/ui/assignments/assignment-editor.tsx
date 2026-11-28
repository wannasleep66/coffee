import {
  Alert,
  Button,
  FileButton,
  Group,
  Modal,
  Select,
  Stack,
  Switch,
  Text,
  TextInput,
} from "@mantine/core";
import { useState } from "react";
import { importAssignments } from "../../domain/assignment-file";
import { assignmentProblem, emptyAssignment } from "../../domain/settings";
import type { DraftBus } from "../../model/use-run-scenario";
import type { useTripChoices } from "../../model/use-trip-choices";
import { CatalogStatus } from "./assignment-fields";

function blankBus(buses: DraftBus[]) {
  let n = buses.length + 1;
  while (buses.some((bus) => bus.assignment.bus_id.trim() === "bus-" + n)) n++;
  return {
    id: crypto.getRandomValues(new Uint32Array(4)).join("-"),
    assignment: emptyAssignment("bus-" + n),
    events: [],
  };
}
export function AssignmentEditor({
  buses,
  catalog,
  save,
  close,
}: {
  buses: DraftBus[];
  catalog: ReturnType<typeof useTripChoices>;
  save: (buses: DraftBus[]) => void;
  close: () => void;
}) {
  const [rows, setRows] = useState(() =>
    (buses.length ? buses : [blankBus([])]).map((bus) => ({
      ...bus,
      route: catalog.selectedTrip(bus.assignment)?.direction.routeId ?? "",
    })),
  );
  const [importError, setImportError] = useState("");
  const [reading, setReading] = useState(false);
  async function loadAssignments(file: File | null) {
    if (!file) return;
    setReading(true);
    setImportError("");
    try {
      const first = rows[0];
      const emptyPlaceholder =
        rows.length === 1 &&
        first.assignment.bus_id === "bus-1" &&
        !first.assignment.trip_id &&
        !first.route &&
        !first.events.length;
      const existing = emptyPlaceholder ? [] : rows;
      const imported = importAssignments(
        await file.text(),
        catalog.trips,
        existing.map((row) => row.assignment),
      );
      setRows([
        ...existing,
        ...imported.map((assignment) => ({
          id: crypto.getRandomValues(new Uint32Array(4)).join("-"),
          route: catalog.selectedTrip(assignment)?.direction.routeId ?? "",
          assignment,
          events: [],
        })),
      ]);
    } catch (error) {
      setImportError(
        error instanceof Error ? error.message : "Не удалось прочитать файл.",
      );
    } finally {
      setReading(false);
    }
  }
  const problem = assignmentProblem(rows.map((row) => row.assignment));
  const routes = catalog.catalog.data ?? [];
  return (
    <Modal
      size={500}
      radius={16}
      padding="lg"
      opened
      centered
      onClose={close}
      title="Маршруты и рейсы"
    >
      <fieldset
        disabled={reading}
        style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
      >
        <Stack>
          <FileButton
            accept=".json,application/json"
            onChange={(file) => void loadAssignments(file)}
          >
            {(props) => (
              <Button
                {...props}
                variant="light"
                disabled={catalog.loading || catalog.failed}
              >
                Добавить назначения из JSON
              </Button>
            )}
          </FileButton>
          <Text size="xs">
            Пример файла: <code>{'[{"bus_id":"bus-1","trip_id":"t101"}]'}</code>
          </Text>
          {importError && (
            <Alert color="red" role="alert">
              {importError}
            </Alert>
          )}
          <CatalogStatus catalog={catalog} />
          {rows.map((row) => {
            const routeId =
              row.route ||
              catalog.selectedTrip(row.assignment)?.direction.routeId;
            const trips = catalog.trips.filter(
              (trip) => trip.direction.routeId === routeId,
            );
            const update = (patch: Partial<typeof row>) =>
              setRows(
                rows.map((other) =>
                  row.id === other.id ? { ...row, ...patch } : other,
                ),
              );
            return (
              <Stack key={row.id} gap="xs">
                <Select
                  label="Маршрут"
                  searchable
                  data={routes.map((route) => ({
                    value: route.route_id,
                    label: route.name,
                  }))}
                  value={routeId || null}
                  onChange={(route) =>
                    update({
                      route: route ?? "",
                      assignment: catalog.assignTrip(row.assignment, null),
                    })
                  }
                />
                <Select
                  label="Рейс по расписанию"
                  searchable
                  disabled={!routeId}
                  data={trips.map((trip) => ({
                    value: trip.trip_id,
                    label: [
                      trip.direction.from_stop_name +
                        " → " +
                        trip.direction.to_stop_name,
                      new Date(trip.departure_at).toLocaleString("ru-RU", {
                        timeZone: trip.timezone,
                      }),
                      trip.trip_id,
                    ].join(" · "),
                  }))}
                  value={row.assignment.trip_id || null}
                  onChange={(id) =>
                    update({
                      assignment: catalog.assignTrip(row.assignment, id),
                    })
                  }
                />
                {catalog.selectedTrip(row.assignment)?.closed && (
                  <Switch
                    label="Повторять круги до остановки прогона"
                    checked={row.assignment.repeat_forever}
                    onChange={(event) =>
                      update({
                        assignment: {
                          ...row.assignment,
                          repeat_forever: event.currentTarget.checked,
                        },
                      })
                    }
                  />
                )}
                <TextInput
                  label="ID автобуса"
                  value={row.assignment.bus_id}
                  onChange={(e) =>
                    update({
                      assignment: {
                        ...row.assignment,
                        bus_id: e.currentTarget.value,
                      },
                    })
                  }
                />
                {rows.length > 1 && (
                  <Button
                    variant="subtle"
                    onClick={() =>
                      setRows(rows.filter((other) => other.id !== row.id))
                    }
                  >
                    Убрать автобус
                  </Button>
                )}
              </Stack>
            );
          })}
          <Button
            variant="light"
            onClick={() => setRows([...rows, { ...blankBus(rows), route: "" }])}
          >
            Добавить автобус
          </Button>
          {problem && <Text size="sm">{problem}</Text>}
          <Group justify="end">
            <Button variant="default" onClick={close}>
              Отмена
            </Button>
            <Button
              disabled={
                !!problem ||
                rows.some((row) => !catalog.selectedTrip(row.assignment))
              }
              onClick={() =>
                save(
                  rows.map(({ id, assignment, events }) => ({
                    id,
                    assignment: {
                      ...assignment,
                      bus_id: assignment.bus_id.trim(),
                    },
                    events,
                  })),
                )
              }
            >
              Применить
            </Button>
          </Group>
        </Stack>
      </fieldset>
    </Modal>
  );
}
