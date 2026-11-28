import { Button, Select, Stack, Switch, Text, TextInput } from "@mantine/core";
import type { Assignment } from "../domain/settings";
import type { useTripChoices } from "../model/use-trip-choices";

type Catalog = ReturnType<typeof useTripChoices>;
export function CatalogStatus({ catalog }: { catalog: Catalog }) {
  return (
    <>
      {catalog.loading && <Text role="status">Загружаем рейсы…</Text>}
      {catalog.failed && (
        <Text role="alert" c="red">
          Не удалось загрузить каталог рейсов полностью.
        </Text>
      )}
      {!catalog.failed && !catalog.loading && !catalog.trips.length && (
        <Text>В каталоге пока нет рейсов.</Text>
      )}
      <Button
        variant="subtle"
        size="compact-xs"
        onClick={() => void catalog.refresh()}
      >
        Обновить рейсы
      </Button>
    </>
  );
}

export function AssignmentFields({
  assignment,
  onChange,
  catalog,
  allowRepeat = false,
}: {
  assignment: Assignment;
  onChange: (value: Assignment) => void;
  catalog: Catalog;
  allowRepeat?: boolean;
}) {
  const selected = catalog.selectedTrip(assignment);
  return (
    <Stack gap="xs">
      <TextInput
        label="ID автобуса"
        value={assignment.bus_id}
        onChange={(e) =>
          onChange({ ...assignment, bus_id: e.currentTarget.value })
        }
      />
      <Select
        label="Рейс по расписанию"
        searchable
        value={selected?.trip_id ?? null}
        data={catalog.trips.map((t) => ({
          value: t.trip_id,
          label: [
            t.direction.routeName,
            t.direction.from_stop_name + " → " + t.direction.to_stop_name,
            new Date(t.departure_at).toLocaleString("ru-RU", {
              timeZone: t.timezone,
            }),
            t.trip_id,
            t.plan_version,
          ].join(" · "),
        }))}
        onChange={(id) => onChange(catalog.assignTrip(assignment, id))}
      />
      {allowRepeat && selected?.closed && (
        <Switch
          label="Повторять круги до остановки прогона"
          checked={assignment.repeat_forever}
          onChange={(event) =>
            onChange({
              ...assignment,
              repeat_forever: event.currentTarget.checked,
            })
          }
        />
      )}
      {assignment.trip_id && !selected && !catalog.loading && (
        <Text c="red">
          Выбранная версия отсутствует в каталоге. Выберите рейс снова.
        </Text>
      )}
    </Stack>
  );
}
