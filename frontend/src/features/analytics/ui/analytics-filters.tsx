import { Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useId, useState } from "react";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";

const fields = [
  { key: "run_id", label: "Прогон", all: "Все прогоны" },
  { key: "route_id", label: "Маршрут", all: "Все маршруты" },
  { key: "bus_id", label: "Автобус", all: "Все автобусы" },
] as const;

function FilterDialog({
  params,
  trips,
  initial,
  close,
  search,
}: {
  params: URLSearchParams;
  trips: RunSchemas["AnalyticsTrip"][];
  initial: string;
  close: () => void;
  search: (p: URLSearchParams) => void;
}) {
  const id = useId();
  const [draft, setDraft] = useState(() => ({
    run_id: params.get("run_id") ?? "",
    route_id: params.get("route_id") ?? "",
    bus_id: params.get("bus_id") ?? "",
  }));
  const runs = rqClient.useQuery("get", "/api/runs", {
    params: { query: { limit: 100 } },
  });
  const routes = rqClient.useQuery("get", "/api/routes");
  const knownRun =
    runs.data?.items.some((run) => run.run_id === draft.run_id) ||
    trips.some((t) => t.run_id === draft.run_id);
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    { params: { path: { run_id: draft.run_id } } },
    { enabled: knownRun },
  );
  const buses = (detail.data?.assignments ?? trips).filter(
    (t) =>
      (!draft.run_id || draft.run_id === t.run_id) &&
      (!draft.route_id || draft.route_id === t.route_id),
  );
  const choices = {
    run_id: [
      ...new Set([...(runs.data?.items ?? []), ...trips].map((r) => r.run_id)),
    ],
    route_id: [
      ...new Set([...(routes.data ?? []), ...trips].map((r) => r.route_id)),
    ],
    bus_id: [...new Set(buses.map((t) => t.bus_id))],
  };
  const routeNames = new Map(routes.data?.map((r) => [r.route_id, r.name]));
  const runDates = new Map(
    runs.data?.items.map((r) => [
      r.run_id,
      new Date(r.created_at).toLocaleString("ru-RU"),
    ]),
  );
  return (
    <Modal
      opened
      centered
      size={522}
      radius={16}
      padding="lg"
      title="Фильтры аналитики"
      styles={{ title: { fontWeight: 700, fontSize: "1.25rem" } }}
      onClose={close}
      closeButtonProps={{ "aria-label": "Закрыть фильтры" }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const query = new URLSearchParams();
          for (const { key } of fields)
            if (draft[key].trim()) query.set(key, draft[key].trim());
          search(query);
          close();
        }}
      >
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            Сводка и графики обновятся вместе
          </Text>
          {fields.map(({ key, label, all }) => (
            <div key={key}>
              <TextInput
                data-autofocus={key === initial || undefined}
                list={id + key}
                label={label}
                placeholder={all}
                value={draft[key]}
                onChange={(e) =>
                  setDraft({ ...draft, [key]: e.currentTarget.value })
                }
              />
              <datalist id={id + key}>
                {choices[key].map((value) => (
                  <option
                    key={value}
                    value={value}
                    label={
                      key === "route_id"
                        ? routeNames.get(value)
                        : key === "run_id"
                          ? runDates.get(value)
                          : undefined
                    }
                  />
                ))}
              </datalist>
            </div>
          ))}
          <Group justify="end">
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

export function AnalyticsFilters({
  params,
  trips,
  search,
}: {
  params: URLSearchParams;
  trips: RunSchemas["AnalyticsTrip"][];
  search: (p: URLSearchParams) => void;
}) {
  const [initial, setInitial] = useState<string | null>(null);
  return (
    <Group gap="xs">
      {fields.map(({ key, label, all }) => (
        <Button
          key={key}
          variant="default"
          size="xs"
          aria-haspopup="dialog"
          onClick={() => setInitial(key)}
        >
          {params.get(key) ? label + " " + params.get(key) : all}
        </Button>
      ))}
      {fields.some(({ key }) => params.has(key)) && (
        <Button
          size="xs"
          variant="subtle"
          onClick={() => search(new URLSearchParams())}
        >
          Сбросить
        </Button>
      )}
      {initial && (
        <FilterDialog
          params={params}
          trips={trips}
          initial={initial}
          close={() => setInitial(null)}
          search={search}
        />
      )}
    </Group>
  );
}
