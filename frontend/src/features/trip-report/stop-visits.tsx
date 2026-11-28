import { Stack, Table, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const visitStatus = {
  confirmed: "Подтверждено",
  missed: "Пропущено",
  unconfirmed: "Не подтверждено из-за потери связи",
  pending: "Ожидается",
};

const scheduleStatus = {
  on_time: "В пределах допуска",
  early: "Опережение сверх допуска",
  late: "Опоздание сверх допуска",
};

const time = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "medium",
});
const percent = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  maximumFractionDigits: 1,
});
const seconds = new Intl.NumberFormat("ru-RU", {
  signDisplay: "exceptZero",
  maximumFractionDigits: 6,
});

export function StopVisits({ stops }: { stops: RunSchemas["StopResult"] }) {
  return (
    <Stack gap="xs">
      <Title order={3}>Посещения остановок</Title>
      <Text>
        Подтверждено {stops.confirmed_count} из {stops.planned_count} (
        {percent.format(stops.confirmed_fraction)})
      </Text>
      <Table.ScrollContainer minWidth={720} type="native">
        <Table aria-label="Посещения остановок" striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>№</Table.Th>
              <Table.Th>Остановка</Table.Th>
              <Table.Th>Плановое время</Table.Th>
              <Table.Th>Наблюдаемое время</Table.Th>
              <Table.Th>Отклонение</Table.Th>
              <Table.Th>Посещение</Table.Th>
              <Table.Th>Расписание</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {stops.visits.map((visit, index) => (
              <Table.Tr key={visit.visit_id}>
                <Table.Td>{index + 1}</Table.Td>
                <Table.Td>{visit.stop_id}</Table.Td>
                <Table.Td>{time.format(new Date(visit.planned_at))}</Table.Td>
                <Table.Td>
                  {visit.observed_at
                    ? time.format(new Date(visit.observed_at))
                    : "—"}
                </Table.Td>
                <Table.Td>
                  {visit.delta_s === null
                    ? "—"
                    : `${seconds.format(visit.delta_s)} с`}
                </Table.Td>
                <Table.Td>{visitStatus[visit.status]}</Table.Td>
                <Table.Td>
                  {visit.schedule_status
                    ? scheduleStatus[visit.schedule_status]
                    : "—"}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  );
}
