import { QueryStatus } from "@/shared/ui/query-status";
import { Button, Select, Stack, Text, TextInput } from "@mantine/core";
import type { Assignment } from "../../domain/settings";
import type { useTripChoices } from "../../model/use-trip-choices";

type Catalog = ReturnType<typeof useTripChoices>;
export function CatalogStatus({ catalog }: { catalog: Catalog }) {
  return (
    <>
      <QueryStatus
        query={catalog.catalog}
        source="Каталог рейсов"
        loading="Загружаем рейсы…"
        failure="Не удалось загрузить каталог рейсов."
      />
      {catalog.plans.map((query, i) => (
        <QueryStatus
          key={catalog.directions[i].direction_id}
          source={
            catalog.directions[i].routeName +
            " · " +
            catalog.directions[i].to_stop_name
          }
          query={query}
          loading="Загружаем направление…"
          failure="Не удалось загрузить направление."
        />
      ))}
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
}: {
  assignment: Assignment;
  onChange: (value: Assignment) => void;
  catalog: Catalog;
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
      {assignment.trip_id && !selected && !catalog.loading && (
        <Text c="red">
          Выбранная версия отсутствует в каталоге. Выберите рейс снова.
        </Text>
      )}
    </Stack>
  );
}
