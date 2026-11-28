import {
  Badge,
  Button,
  Group,
  Paper,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useStopVisits } from "../model/use-stop-visits";

const status = {
  confirmed: "Подтверждён",
  pending: "Ожидается",
  missed: "Пропуск",
  unconfirmed: "Не подтверждён",
};
const schedule = {
  early: "Опережение",
  on_time: "В допуске",
  late: "Опоздание",
};

export function StopVisits({
  runId,
  stop,
  running,
  close,
}: {
  runId: string;
  stop: { stop_id: string; name: string; timezone: string };
  running: boolean;
  close: () => void;
}) {
  const visits = useStopVisits(runId, stop.stop_id, running);
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: stop.timezone,
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  return (
    <Paper
      component="section"
      aria-label="Карточка остановки"
      withBorder
      p="sm"
      maw="100%"
    >
      <Stack gap="xs">
        <Group justify="space-between">
          <Title order={3}>{stop.name}</Title>
          <Button variant="subtle" size="compact-sm" onClick={close}>
            Закрыть
          </Button>
        </Group>
        <Text size="sm">Проезды за весь прогон · {stop.timezone}</Text>
        {visits.isPending && <Text role="status">Загружаем проезды…</Text>}
        {visits.isError && (
          <Group>
            <Text role="alert">Не удалось загрузить проезды.</Text>
            <Button variant="subtle" onClick={() => void visits.refetch()}>
              Повторить
            </Button>
          </Group>
        )}
        {visits.data?.length === 0 && (
          <Text>Проездов на этой остановке пока нет.</Text>
        )}
        {!!visits.data?.length && (
          <Table.ScrollContainer minWidth={530}>
            <Table>
              <Table.Thead>
                <Table.Tr>
                  {[
                    "Автобус · рейс",
                    "План",
                    "Наблюдение",
                    "Проезд",
                    "Расписание",
                  ].map((label) => (
                    <Table.Th key={label}>{label}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {visits.data.map(({ bus_id, trip_id, run_trip_id, visit }) => (
                  <Table.Tr key={JSON.stringify([run_trip_id, visit.visit_id])}>
                    <Table.Td>
                      {bus_id} · {trip_id}
                    </Table.Td>
                    <Table.Td>
                      {time.format(Date.parse(visit.planned_at))}
                    </Table.Td>
                    <Table.Td>
                      {visit.observed_at
                        ? time.format(Date.parse(visit.observed_at))
                        : "—"}
                    </Table.Td>
                    <Table.Td>
                      <Badge
                        color={
                          {
                            confirmed: "teal",
                            pending: "gray",
                            missed: "red",
                            unconfirmed: "yellow",
                          }[visit.status]
                        }
                      >
                        {status[visit.status]}
                      </Badge>
                    </Table.Td>
                    <Table.Td>
                      {visit.schedule_status
                        ? schedule[visit.schedule_status]
                        : "—"}
                      {visit.delta_s !== null &&
                        ` (${visit.delta_s > 0 ? "+" : ""}${visit.delta_s} с)`}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Stack>
    </Paper>
  );
}
