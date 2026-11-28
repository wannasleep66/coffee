import {
  Button,
  NativeSelect,
  SimpleGrid,
  Stack,
  TextInput,
} from "@mantine/core";
import { kinds, sources, states, type ArchiveFilters } from "./use-run-archive";

function options(labels: Record<string, string>) {
  return [
    { value: "", label: "Все" },
    ...Object.entries(labels).map(([value, label]) => ({ value, label })),
  ];
}
function localInput(iso?: string) {
  if (!iso) return "";
  const value = new Date(iso);
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 19);
}
export function ArchiveSearch({
  filters,
  search,
}: {
  filters: ArchiveFilters;
  search: (value: ArchiveFilters) => void;
}) {
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const read = (key: string) =>
          String(form.get(key) ?? "").trim() || undefined;
        const date = (key: string) => {
          const value = read(key);
          return value ? new Date(value).toISOString() : undefined;
        };
        const count = read("bus_count");
        const choice = <T extends string>(
          name: string,
          labels: Record<T, string>,
        ) => Object.keys(labels).find((key): key is T => key === read(name));
        search({
          created_from: date("created_from"),
          created_to: date("created_to"),
          route_id: read("route_id"),
          bus_id: read("bus_id"),
          bus_count: count === undefined ? undefined : Number(count),
          state: choice("state", states),
          source: choice("source", sources),
          scenario_kind: choice("scenario_kind", kinds),
        });
      }}
    >
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            name="created_from"
            type="datetime-local"
            step="any"
            label="Создан с"
            defaultValue={localInput(filters.created_from)}
          />
          <TextInput
            name="created_to"
            type="datetime-local"
            step="any"
            label="Создан до (исключая)"
            defaultValue={localInput(filters.created_to)}
          />
          <TextInput
            name="route_id"
            label="Маршрут"
            defaultValue={filters.route_id}
          />
          <TextInput
            name="bus_id"
            label="Автобус"
            defaultValue={filters.bus_id}
          />
          <TextInput
            type="number"
            min={0}
            step={1}
            name="bus_count"
            label="Число автобусов"
            defaultValue={filters.bus_count}
          />
          <NativeSelect
            name="state"
            label="Состояние"
            data={options(states)}
            defaultValue={filters.state}
          />
          <NativeSelect
            name="source"
            label="Источник"
            data={options(sources)}
            defaultValue={filters.source}
          />
          <NativeSelect
            name="scenario_kind"
            label="Событие сценария"
            data={options(kinds)}
            defaultValue={filters.scenario_kind}
          />
        </SimpleGrid>
        <Button type="submit">Найти прогоны</Button>
      </Stack>
    </form>
  );
}
