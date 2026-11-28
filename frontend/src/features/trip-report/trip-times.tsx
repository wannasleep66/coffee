import { Table } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

export function TripTimes({
  report,
  timezone,
}: {
  report: RunSchemas["Report"];
  timezone?: string;
}) {
  const time = new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "short",
    timeStyle: "long",
    timeZone: timezone,
  });
  function timestamp(value: string | null) {
    return value === null ? (
      "Неизвестно"
    ) : (
      <time dateTime={value}>{time.format(new Date(value))}</time>
    );
  }
  return (
    <Table aria-label="Время рейса" fz="sm">
      <Table.Thead>
        <Table.Tr>
          <Table.Th scope="col">Этап</Table.Th>
          <Table.Th scope="col">План</Table.Th>
          <Table.Th scope="col">Факт</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        <Table.Tr>
          <Table.Th scope="row">Начало</Table.Th>
          <Table.Td>{timestamp(report.planned_start)}</Table.Td>
          <Table.Td>{timestamp(report.actual_start)}</Table.Td>
        </Table.Tr>
        <Table.Tr>
          <Table.Th scope="row">Окончание</Table.Th>
          <Table.Td>{timestamp(report.planned_end)}</Table.Td>
          <Table.Td>{timestamp(report.actual_end)}</Table.Td>
        </Table.Tr>
      </Table.Tbody>
    </Table>
  );
}
