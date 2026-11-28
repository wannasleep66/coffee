import {
  Alert,
  Button,
  Group,
  Select,
  Skeleton,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import type { ReactNode } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { rqClient } from "@/shared/api/instance";
import { QueryStatus } from "@/shared/ui/query-status";
import { AnalyticsFilters } from "./ui/analytics-filters";
import { TripAnalytics } from "./ui/trip-analytics";
import { TripComparison } from "./ui/trip-comparison";
import { info } from "./ui/assets";
import classes from "./analytics.module.css";

const id = z
  .string()
  .trim()
  .min(1)
  .refine((value) => !value.includes("\0"));
const filters = z.object({
  run_id: id.optional(),
  route_id: id.optional(),
  bus_id: id.optional(),
  cursor: id.optional(),
});
const metrics = [
  ["runs", "Прогоны"],
  ["trips", "Рейсы"],
  ["completed", "Завершённые рейсы"],
  ["interrupted", "Прерванные рейсы"],
  ["passed", "С зачётом"],
  ["failed", "С незачётом"],
  ["deviations", "Сходы"],
  ["matched", "Совпадения"],
  ["missed", "Пропуски"],
  ["false_positive", "Ложные срабатывания"],
] as const;

export function Component() {
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const [params, setParams] = useSearchParams();
  const values: Record<string, string> = {};
  params.forEach((value, key) => {
    values[key] = value;
  });
  const parsed = filters.safeParse(values);
  const result = rqClient.useQuery(
    "get",
    "/api/analytics",
    { params: { query: parsed.data } },
    { enabled: parsed.success, refetchInterval: 5000 },
  );
  const data = parsed.success ? result.data : undefined;
  const execution = params.get("execution");
  const trip = execution
    ? data?.trips.find((t) => t.run_trip_id === execution)
    : data?.trips[0];
  function update(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key);
    else next.set(key, value);
    if (key === "view" && value === "comparison" && trip)
      next.set("execution", trip.run_trip_id);
    if (key === "cursor") next.delete("execution");
    setParams(next);
  }
  const comparing = !!trip && params.get("view") === "comparison";
  const totals = (
    <dl
      className={classes.Metrics}
      data-filtered={
        !!(
          parsed.data?.run_id ||
          parsed.data?.route_id ||
          parsed.data?.bus_id
        ) || undefined
      }
    >
      {metrics.map(([key, label]) => (
        <div key={key}>
          <dt>{label}</dt>
          <dd data-metric={key}>
            {data ? (
              data.totals[key]
            ) : (
              <Skeleton width="2ch" height="1em" my="0.25em" />
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
  return (
    <Stack gap="sm">
      <Group
        component="header"
        justify="space-between"
        align="start"
        wrap="nowrap"
      >
        <div>
          <Title order={1} size="h3">
            {comparing ? "Сверка с эталоном" : "Аналитика"}
          </Title>
          <Text size="sm" c="dimmed">
            {comparing
              ? "Прогон " +
                trip.run_id +
                " · рейс " +
                trip.trip_id +
                " · автобус " +
                trip.bus_id
              : "Результаты и сверка с эталоном"}
          </Text>
        </div>
        {comparing ? (
          <Button
            size="xs"
            variant="default"
            onClick={() => update("view", null)}
          >
            Назад
          </Button>
        ) : (
          toggle
        )}
      </Group>
      {!comparing && (
        <AnalyticsFilters
          key={params.toString()}
          params={params}
          trips={data?.trips ?? []}
          search={setParams}
        />
      )}
      {parsed.success ? (
        <QueryStatus
          query={result}
          source="Аналитика"
          loading="Загружаем сводку…"
          skeleton={totals}
          failure="Не удалось загрузить сводку."
        />
      ) : (
        <Alert color="red">Проверьте параметры поиска.</Alert>
      )}
      {trip && comparing && <TripComparison trip={trip} />}
      {data && !comparing && totals}
      {data &&
        !comparing &&
        (trip ? (
          <>
            {data.trips.length > 1 ? (
              <Select
                label="Выполнение рейса"
                searchable
                value={trip.run_trip_id}
                allowDeselect={false}
                data={data.trips.map((t) => ({
                  value: t.run_trip_id,
                  label:
                    t.trip_id +
                    " · автобус " +
                    t.bus_id +
                    " · прогон " +
                    t.run_id,
                }))}
                onChange={(v) => update("execution", v)}
              />
            ) : (
              <Title order={2} size="h4">
                Рейс {trip.trip_id} · автобус {trip.bus_id}
              </Title>
            )}
            <TripAnalytics trip={trip} />
            <Group>
              <Button
                variant="default"
                onClick={() => update("view", "comparison")}
              >
                Сверка с эталоном
              </Button>
            </Group>
          </>
        ) : data.trips.length > 0 ? (
          <Alert
            color="yellow"
            title="Выбранного выполнения нет на этой странице"
          >
            <Button
              size="xs"
              variant="default"
              onClick={() => update("execution", null)}
            >
              Открыть первый рейс выборки
            </Button>
          </Alert>
        ) : (
          <section className={classes.Empty}>
            <img src={info} alt="" />
            <Title order={2} size="h4">
              Нет данных для сверки
            </Title>
            <Text size="sm">
              Выберите прогон с завершёнными рейсами или измените фильтры.
            </Text>
            {params.size > 0 && (
              <Button variant="default" size="xs" onClick={() => setParams({})}>
                Сбросить фильтры
              </Button>
            )}
          </section>
        ))}
      {!comparing && (
        <Group>
          {params.has("cursor") && (
            <Button variant="subtle" onClick={() => update("cursor", null)}>
              К началу списка
            </Button>
          )}
          {data?.next_cursor && (
            <Button
              variant="default"
              onClick={() => update("cursor", data.next_cursor)}
            >
              Следующая страница
            </Button>
          )}
        </Group>
      )}
    </Stack>
  );
}
