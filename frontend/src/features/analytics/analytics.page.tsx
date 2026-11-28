import { Alert, Anchor, Button, Card, Stack, Text, Title } from "@mantine/core";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";
import { AnalyticsFilters } from "./analytics-filters";

const identifier = z
  .string()
  .min(1)
  .refine((value) => !value.includes("\0"));
const filters = z.object({
  run_id: identifier.optional(),
  route_id: identifier.optional(),
  bus_id: identifier.optional(),
  cursor: z.string().min(1).optional(),
});
const verdicts = { pass: "Зачёт", fail: "Незачёт" };

export function Component() {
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
    { enabled: parsed.success },
  );
  const data = parsed.success ? result.data : undefined;
  const nextCursor = data?.next_cursor;
  return (
    <Stack>
      <Title order={2}>Аналитика рейсов</Title>
      <AnalyticsFilters
        key={params.toString()}
        params={params}
        search={setParams}
      />
      {!parsed.success && (
        <Alert color="red">Проверьте параметры поиска.</Alert>
      )}
      {parsed.success && result.isPending && (
        <Text role="status">Загружаем сводку…</Text>
      )}
      {parsed.success && result.isError && (
        <Alert color="red">
          Не удалось загрузить сводку.{" "}
          <Button variant="subtle" onClick={() => void result.refetch()}>
            Повторить
          </Button>
        </Alert>
      )}
      {data && (
        <>
          <Title order={3}>Сводка</Title>
          <Text>
            Завершено {data.totals.completed} · Зачтено {data.totals.passed} ·
            Не зачтено {data.totals.failed}
          </Text>
          <Text>Сходов с маршрута {data.totals.deviations}</Text>
          <Text>
            Совпадений {data.totals.matched} · Пропусков {data.totals.missed} ·
            Ложных срабатываний {data.totals.false_positive}
          </Text>
          <Title order={3}>Выполнения рейсов</Title>
          {data.trips.length === 0 && (
            <Text>По выбранным условиям рейсов нет.</Text>
          )}
          {data.trips.map((trip) => (
            <Card
              key={JSON.stringify([trip.run_id, trip.run_trip_id])}
              withBorder
            >
              <Anchor
                component={Link}
                to={routes.reportFor(trip.run_id, trip.run_trip_id)}
              >
                Отчёт по рейсу {trip.trip_id} · автобус {trip.bus_id}
              </Anchor>
              <Text size="sm">
                Маршрут {trip.route_id} ·{" "}
                {trip.verdict ? verdicts[trip.verdict] : "Без вердикта"}
              </Text>
              <Text size="xs" c="dimmed" style={{ overflowWrap: "anywhere" }}>
                Прогон {trip.run_id}
              </Text>
            </Card>
          ))}
          {nextCursor && (
            <Button
              onClick={() => {
                const next = new URLSearchParams(params);
                next.set("cursor", nextCursor);
                setParams(next);
              }}
            >
              Следующая страница
            </Button>
          )}
        </>
      )}
    </Stack>
  );
}
