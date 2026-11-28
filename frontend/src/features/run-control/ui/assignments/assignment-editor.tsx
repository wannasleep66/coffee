import {
  Button,
  Group,
  Modal,
  Select,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useState } from "react";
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
      <Stack>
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
                  update({ assignment: catalog.assignTrip(row.assignment, id) })
                }
              />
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
    </Modal>
  );
}
