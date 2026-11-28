import { Disclosure } from "@/shared/ui/disclosure";
import { states } from "../model/run-state";
import {
  Autocomplete,
  Button,
  Group,
  Modal,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useState } from "react";
import { rqClient } from "@/shared/api/instance";
import { kinds, sources, type ArchiveFilters } from "../model/use-run-archive";

function options(labels: Record<string, string>) {
  return Object.entries(labels).map(([value, label]) => ({ value, label }));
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
  close,
}: {
  filters: ArchiveFilters;
  search: (value: ArchiveFilters) => void;
  close: () => void;
}) {
  const routes = rqClient.useQuery("get", "/api/routes");
  const routeChoices = (routes.data ?? []).map((r) => ({
    id: r.route_id,
    label: r.name + " · " + r.route_id,
  }));
  const localFrom = localInput(filters.created_from);
  const localTo = localInput(filters.created_to);
  const nextDay = new Date(localFrom);
  nextDay.setDate(nextDay.getDate() + 1);
  const singleDay =
    localFrom.endsWith("T00:00:00") &&
    nextDay.getTime() === new Date(localTo).getTime();
  const [period, setPeriod] = useState(
    !singleDay && Boolean(localFrom || localTo),
  );
  const [error, setError] = useState("");
  return (
    <Modal
      opened
      onClose={close}
      title="Фильтры прогонов"
      yOffset="min(15dvh, 136px)"
      padding="lg"
      overlayProps={{ color: "#112738", backgroundOpacity: 0.21 }}
      styles={{ title: { fontWeight: 700, fontSize: 22 } }}
      size={476}
      radius="lg"
      closeButtonProps={{
        "aria-label": "Закрыть фильтры",
        icon: "Назад",
        w: 68,
      }}
    >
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
          let from = date("created_from"),
            to = date("created_to");
          const day = read("day");
          if (day && !period) {
            const start = new Date(day + "T00:00:00");
            const next = new Date(start);
            next.setDate(next.getDate() + 1);
            from = start.toISOString();
            to = next.toISOString();
          }
          if (from && to && Date.parse(from) >= Date.parse(to)) {
            setError("Конец периода должен быть позже начала.");
            return;
          }
          const choice = <T extends string>(
            name: string,
            labels: Record<T, string>,
          ) => Object.keys(labels).find((key): key is T => key === read(name));
          const count = read("bus_count");
          const route = read("route_id");
          search({
            created_from: from,
            created_to: to,
            route_id: routeChoices.find((r) => r.label === route)?.id ?? route,
            bus_id: read("bus_id"),
            bus_count: count === undefined ? undefined : Number(count),
            state: choice("state", states),
            source: choice("source", sources),
            scenario_kind: choice("scenario_kind", kinds),
          });
          close();
        }}
      >
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            Параметры сохранённых прогонов
          </Text>
          <Group justify="space-between">
            <Text size="sm" fw={600}>
              Дата запуска
            </Text>
            <Button
              type="button"
              variant="subtle"
              size="compact-xs"
              onClick={() => {
                setPeriod(!period);
                setError("");
              }}
            >
              {period ? "Выбрать день" : "Выбрать период"}
            </Button>
          </Group>
          {period ? (
            <SimpleGrid cols={{ base: 1, xs: 2 }}>
              <TextInput
                label="Создан с"
                name="created_from"
                type="datetime-local"
                step="any"
                defaultValue={localInput(filters.created_from)}
              />
              <TextInput
                label="Создан до (исключая)"
                name="created_to"
                type="datetime-local"
                step="any"
                defaultValue={localInput(filters.created_to)}
              />
            </SimpleGrid>
          ) : (
            <TextInput
              aria-label="Дата запуска"
              name="day"
              type="date"
              defaultValue={singleDay ? localFrom.slice(0, 10) : ""}
            />
          )}
          <Autocomplete
            label="Маршрут"
            clearable
            placeholder="Все маршруты"
            name="route_id"
            defaultValue={filters.route_id}
            data={routeChoices.map((r) => r.label)}
          />
          <TextInput
            label="Число автобусов"
            name="bus_count"
            type="number"
            min={0}
            step={1}
            defaultValue={filters.bus_count}
          />
          <Disclosure
            label="Другие параметры"
            defaultOpened={Boolean(
              filters.bus_id ||
              filters.source ||
              filters.state ||
              filters.scenario_kind,
            )}
          >
            <SimpleGrid cols={{ base: 1, xs: 2 }}>
              <TextInput
                name="bus_id"
                label="Автобус"
                defaultValue={filters.bus_id}
              />
              <Select
                clearable
                placeholder="Все"
                name="state"
                label="Состояние"
                data={options(states)}
                defaultValue={filters.state}
              />
              <Select
                clearable
                placeholder="Все"
                name="source"
                label="Источник"
                data={options(sources)}
                defaultValue={filters.source}
              />
              <Select
                clearable
                placeholder="Все"
                name="scenario_kind"
                label="Событие сценария"
                data={options(kinds)}
                defaultValue={filters.scenario_kind}
              />
            </SimpleGrid>
          </Disclosure>
          {error && (
            <Text c="red" size="sm" role="alert">
              {error}
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              Отмена
            </Button>
            <Button type="submit">Показать результаты</Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
