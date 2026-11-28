import { Table } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const timeFormat = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "long",
});

function Timestamp({ value }: { value: string | null }) {
  if (value === null) return "Неизвестно";
  return <time dateTime={value}>{timeFormat.format(new Date(value))}</time>;
}

export function TripTimes({ report }: { report: RunSchemas["Report"] }) {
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
          <Table.Td>
            <Timestamp value={report.planned_start} />
          </Table.Td>
          <Table.Td>
            <Timestamp value={report.actual_start} />
          </Table.Td>
        </Table.Tr>
        <Table.Tr>
          <Table.Th scope="row">Окончание</Table.Th>
          <Table.Td>
            <Timestamp value={report.planned_end} />
          </Table.Td>
          <Table.Td>
            <Timestamp value={report.actual_end} />
          </Table.Td>
        </Table.Tr>
      </Table.Tbody>
    </Table>
  );
}
