import { Alert, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { TripVerdict } from "@/features/trip-report";
import type { RunSchemas } from "@/shared/api/schema";

const statuses = {
  matched: "Совпадение",
  missed: "Пропуск",
  false_positive: "Ложное срабатывание",
  unscored: "Вне оценки",
};
const eventNames = {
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
const time = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "medium",
});
function EventInterval({
  event,
}: {
  event?: RunSchemas["ReferenceEvent"] | RunSchemas["DetectedEvent"];
}) {
  if (!event) return <>—</>;
  return (
    <>
      <Text size="sm" fw={500}>
        {eventNames[event.kind]} {event.visit_id && `· ${event.visit_id}`}
      </Text>
      <Text size="xs">
        {time.format(new Date(event.started_at))} —{" "}
        {event.ended_at
          ? time.format(new Date(event.ended_at))
          : "окончание не указано"}
      </Text>
    </>
  );
}

export function TripComparison({ data }: { data: RunSchemas["Comparison"] }) {
  const references = new Map(
    data.reference_events.map((event) => [event.event_id, event]),
  );
  const detected = new Map(
    data.detected_events.map((event) => [event.event_id, event]),
  );
  const referenceReasonIds = new Set(
    data.reference?.reasons.flatMap((reason) => reason.event_ids),
  );
  const reasonEpisodes = data.reference_episodes.filter((episode) =>
    referenceReasonIds.has(episode.event_id),
  );
  const disagree =
    data.observed &&
    data.reference &&
    data.observed.verdict !== data.reference.verdict;
  const missing = new Set(data.missing_observation_visit_ids);
  const failedDecision =
    data.observed?.verdict === "fail" ? data.observed : data.reference;
  const implicatedVisits = new Set(
    failedDecision?.reasons.flatMap((reason) => reason.visit_ids),
  );
  const affected = [...missing].filter((id) => implicatedVisits.has(id));
  return (
    <Stack gap="sm">
      <Title order={3}>Сверка с эталоном</Title>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <Stack gap="xs">
          <Title order={4}>По GPS</Title>
          <TripVerdict decision={data.observed} />
        </Stack>
        <Stack gap="xs">
          <Title order={4}>По фактическому движению</Title>
          {data.available ? (
            <TripVerdict decision={data.reference} />
          ) : (
            <Text>Эталон недоступен.</Text>
          )}
          {reasonEpisodes.map((episode) => (
            <Text key={episode.event_id} size="sm">
              Сход с трассы · {time.format(new Date(episode.started_at))} —{" "}
              {episode.ended_at
                ? time.format(new Date(episode.ended_at))
                : "окончание не указано"}
              {" · "}
              {Math.round(episode.max_distance_m)} м от трассы
            </Text>
          ))}
        </Stack>
      </SimpleGrid>
      {disagree && (
        <Alert color="orange" title="Вердикты расходятся">
          {affected.length
            ? `Посещения, повлиявшие на незачёт ${data.observed?.verdict === "fail" ? "по GPS" : "по фактическому движению"}, попали в интервал потери наблюдений: ${affected.join(", ")}.`
            : "Сработавшие правила и их фактические значения приведены у каждого вердикта."}
        </Alert>
      )}
      {missing.size > 0 && (!disagree || affected.length < missing.size) && (
        <Text>
          Посещения без подтверждения из-за потери GPS:{" "}
          {[...missing].join(", ")}
        </Text>
      )}
      {data.available &&
        (data.matches.length ? (
          <Table.ScrollContainer minWidth={510} type="native">
            <Table striped aria-label="Сверка интервалов событий">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Результат</Table.Th>
                  <Table.Th>Заложенное событие</Table.Th>
                  <Table.Th>Обнаруженное событие</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.matches.map((match) => (
                  <Table.Tr
                    key={JSON.stringify([
                      match.reference_id,
                      match.detected_id,
                    ])}
                  >
                    <Table.Th scope="row">{statuses[match.status]}</Table.Th>
                    <Table.Td>
                      <EventInterval
                        event={
                          match.reference_id
                            ? references.get(match.reference_id)
                            : undefined
                        }
                      />
                    </Table.Td>
                    <Table.Td>
                      <EventInterval
                        event={
                          match.detected_id
                            ? detected.get(match.detected_id)
                            : undefined
                        }
                      />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        ) : (
          <Text>Событий для сверки нет.</Text>
        ))}
    </Stack>
  );
}
