import { Stack, Table, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const seconds = new Intl.NumberFormat("ru-RU", {
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});
const visitLabels = {
  confirmed: "Подтверждено",
  pending: "Ожидается",
  missed: "Пропуск",
  unconfirmed: "Потеря GPS",
};

export function ScheduleChart({
  visits,
}: {
  visits: RunSchemas["VisitResult"][];
}) {
  const maximum = visits.reduce(
    (acc, visit) => Math.max(acc, Math.abs(visit.delta_s ?? 0)),
    1,
  );
  return (
    <Stack gap="xs">
      <Title order={3}>Отклонение от расписания</Title>
      {visits.length === 0 ? (
        <Text>Нет плановых посещений.</Text>
      ) : (
        <>
          <Text size="sm">Слева от нуля — опережение, справа — опоздание.</Text>
          <Table striped aria-label="Отклонения и пропуски по остановкам">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Остановка</Table.Th>
                <Table.Th>Отклонение, с</Table.Th>
                <Table.Th>Посещение</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {visits.map((visit, index) => {
                const delta = visit.delta_s;
                const width = (Math.abs(delta ?? 0) / maximum) * 48;
                return (
                  <Table.Tr key={visit.visit_id}>
                    <Table.Th scope="row">
                      {index + 1}. {visit.stop_id}
                    </Table.Th>
                    <Table.Td>
                      {delta === null ? (
                        "—"
                      ) : (
                        <>
                          <svg
                            width="100%"
                            height="14"
                            viewBox="0 0 100 14"
                            preserveAspectRatio="none"
                            aria-hidden="true"
                          >
                            <line
                              x1="50"
                              y1="0"
                              x2="50"
                              y2="14"
                              stroke="currentColor"
                              vectorEffect="non-scaling-stroke"
                            />
                            <rect
                              x={delta < 0 ? 50 - width : 50}
                              y="3"
                              width={Math.max(0.5, width)}
                              height="8"
                              fill="var(--mantine-color-blue-7)"
                            />
                          </svg>
                          {seconds.format(delta)}
                        </>
                      )}
                    </Table.Td>
                    <Table.Td>{visitLabels[visit.status]}</Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </>
      )}
    </Stack>
  );
}
