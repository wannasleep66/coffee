import {
  Skeleton,
  Alert,
  Anchor,
  Badge,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { Link } from "react-router-dom";
import { TripVerdict } from "@/features/trip-report";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import classes from "../analytics.module.css";

const statuses = {
  matched: ["Совпадение", "green"],
  missed: ["Пропуск", "orange"],
  false_positive: ["Ложное срабатывание", "red"],
  unscored: ["Вне оценки", "gray"],
} as const;
const names = {
  traffic: "Пробка",
  early: "Опережение",
  late: "Опоздание",
  detour: "Объезд",
  gps_loss: "Потеря GPS",
  gps_noise: "Шум GPS",
  gps_outlier: "Выброс GPS",
  missed_stop: "Пропуск остановки",
  deviation: "Сход с трассы",
  gps_gap: "Разрыв GPS",
};

type Event = RunSchemas["ReferenceEvent"] | RunSchemas["DetectedEvent"];

function Interval({
  event,
  clock,
}: {
  event?: Event;
  clock: Intl.DateTimeFormat;
}) {
  if (!event) return <>—</>;
  return (
    <Stack gap={2}>
      <Text fw={600} size="sm">
        {names[event.kind]}
      </Text>
      <Text size="xs">
        <time dateTime={event.started_at}>
          {clock.format(Date.parse(event.started_at))}
        </time>
        {" – "}
        {event.ended_at ? (
          <time dateTime={event.ended_at}>
            {clock.format(Date.parse(event.ended_at))}
          </time>
        ) : (
          "окончание не указано"
        )}
      </Text>
      <Anchor size="xs" component={Link} to={routes.intervalOnMap(event)}>
        На карте
      </Anchor>
    </Stack>
  );
}

function Intervals({
  data,
  clock,
}: {
  data: RunSchemas["Comparison"];
  clock: Intl.DateTimeFormat;
}) {
  const references = new Map(data.reference_events.map((e) => [e.event_id, e]));
  const detections = new Map(data.detected_events.map((e) => [e.event_id, e]));
  const gaps = data.detected_events.filter((e) => e.kind === "gps_gap");
  if (!data.matches.length) return <Text>Событий для сверки нет.</Text>;
  return (
    <Table.ScrollContainer minWidth={490} type="native">
      <Table aria-label="Сверка интервалов событий">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Эталон</Table.Th>
            <Table.Th>Обнаружено по GPS</Table.Th>
            <Table.Th>Сопоставление</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.matches.map((m) => {
            const ref = m.reference_id
              ? references.get(m.reference_id)
              : undefined;
            const det = m.detected_id
              ? detections.get(m.detected_id)
              : undefined;
            const gap =
              ref &&
              m.status === "missed" &&
              gaps.find(
                (g) =>
                  Date.parse(g.started_at) <= Date.parse(ref.started_at) &&
                  (!g.ended_at ||
                    (ref.ended_at &&
                      Date.parse(ref.ended_at) <= Date.parse(g.ended_at))),
              );
            return (
              <Table.Tr key={JSON.stringify([m.reference_id, m.detected_id])}>
                <Table.Td>
                  <Interval event={ref} clock={clock} />
                </Table.Td>
                <Table.Td>
                  <Interval event={det} clock={clock} />
                  {gap && (
                    <Text size="xs">
                      Эталонный интервал попал в разрыв GPS.{" "}
                      <Anchor
                        size="xs"
                        component={Link}
                        to={routes.intervalOnMap(gap)}
                      >
                        Открыть потерю GPS
                      </Anchor>
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>
                  <Badge variant="light" color={statuses[m.status][1]}>
                    {statuses[m.status][0]}
                  </Badge>
                </Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

export function TripComparison({
  trip,
}: {
  trip: RunSchemas["AnalyticsTrip"];
}) {
  const params = {
    path: { run_id: trip.run_id, run_trip_id: trip.run_trip_id },
  };
  const comparison = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/comparison",
    { params },
    { refetchInterval: 5000 },
  );
  const detail = rqClient.useQuery("get", "/api/runs/{run_id}", {
    params: { path: { run_id: trip.run_id } },
  });
  const plan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params },
    { staleTime: Infinity },
  );
  const data = comparison.data;
  const reasonIds = new Set(
    data?.reference?.reasons.flatMap((reason) => reason.event_ids),
  );
  const referenceEpisodes =
    data?.reference_episodes?.filter((episode) =>
      reasonIds.has(episode.event_id),
    ) ?? [];
  const rules = detail.data?.rules;
  const clock = new Intl.DateTimeFormat("ru-RU", {
    timeZone: plan.data?.timezone,
    dateStyle: "short",
    timeStyle: "medium",
  });
  const missing = new Set(data?.missing_observation_visit_ids);
  const affected =
    data?.observed?.reasons
      .flatMap((r) => r.visit_ids)
      .filter((id) => missing.has(id)) ?? [];
  return (
    <Stack gap="sm">
      <QueryStatus
        query={comparison}
        source="Сверка"
        loading="Загружаем сверку…"
        skeleton={
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Skeleton height={96} />
            <Skeleton height={96} />
          </SimpleGrid>
        }
        failure="Не удалось загрузить сверку."
      />

      {data && (
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <section className={classes.Decision}>
            <Title order={2} size="h5">
              По GPS
            </Title>
            <TripVerdict decision={data.observed} />
          </section>
          <section className={classes.Decision}>
            <Title order={2} size="h5">
              По фактическому движению
            </Title>
            {data.available ? (
              <TripVerdict decision={data.reference} />
            ) : (
              <Text size="sm">
                {detail.data?.source === "import"
                  ? "Эталон недоступен. Импортированный трек содержит только GPS-наблюдения."
                  : "Эталон недоступен. Для этого рейса нет записи фактического движения."}
              </Text>
            )}
          </section>
        </SimpleGrid>
      )}
      <QueryStatus
        query={detail}
        source="Правила прогона"
        loading={data ? "Загружаем правила…" : undefined}
        skeleton={<Skeleton height={72} />}
        failure="Не удалось загрузить правила."
      />
      {data && (
        <>
          {rules && (
            <Alert color="blue" title="Правила прогона">
              Допуск маршрута {rules.route_tolerance_m} м · опережение до{" "}
              {rules.early_tolerance_s} с · опоздание до{" "}
              {rules.late_tolerance_s} с · минимум подтверждённых посещений{" "}
              {+(rules.min_confirmed_fraction * 100).toFixed(2)}%. Незачёт при
              сходе — {rules.fail_on_deviation ? "да" : "нет"}, при нарушении
              расписания — {rules.fail_on_schedule_violation ? "да" : "нет"}.
              Допуск сверки {rules.match_tolerance_s} с.
            </Alert>
          )}
          {data.observed &&
            data.reference &&
            data.observed.verdict !== data.reference.verdict && (
              <Alert color="orange" title="Вердикты расходятся">
                {affected.length
                  ? "На незачёт по GPS повлияли посещения без наблюдений: " +
                    [...new Set(affected)].join(", ") +
                    "."
                  : "Сработавшие правила и их фактические значения приведены у каждого вердикта."}
              </Alert>
            )}
          {referenceEpisodes.map((episode) => (
            <Text key={episode.event_id} size="sm">
              Эталонный сход с трассы ·{" "}
              {clock.format(Date.parse(episode.started_at))} —{" "}
              {episode.ended_at
                ? clock.format(Date.parse(episode.ended_at))
                : "окончание не указано"}{" "}
              · {Math.round(episode.max_distance_m)} м от трассы
            </Text>
          ))}
          {missing.size > 0 && (
            <Text size="sm">
              Посещения без подтверждения из-за потери GPS:{" "}
              {[...missing].join(", ")}
            </Text>
          )}
          {data.available && (
            <>
              <Title order={2} size="h4">
                Интервалы событий
              </Title>
              <Intervals data={data} clock={clock} />
            </>
          )}
        </>
      )}
    </Stack>
  );
}
