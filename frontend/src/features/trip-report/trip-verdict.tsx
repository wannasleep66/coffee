import { Badge, Stack, Table, Text } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const ruleNames = {
  min_confirmed_fraction: "Доля подтверждённых посещений",
  fail_on_deviation: "Наличие сходов с маршрута",
  fail_on_schedule_violation: "Наличие нарушений расписания",
} satisfies Record<RunSchemas["Reason"]["rule"], string>;

const percent = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  maximumSignificantDigits: 17,
});

function ruleValue(value: number | boolean) {
  if (typeof value === "boolean") return value ? "Да" : "Нет";
  return percent.format(value);
}

export function TripVerdict({
  decision,
  state,
}: {
  decision: RunSchemas["Decision"] | null;
  state?: RunSchemas["TripState"];
}) {
  if (!decision) {
    if (!state) return <Text>Вердикт пока недоступен.</Text>;
    if (state === "interrupted")
      return <Text>Рейс прерван. Вердикт не вынесен.</Text>;
    if (state === "failed")
      return <Text>Рейс завершился с ошибкой. Вердикт не вынесен.</Text>;
    return <Text role="status">Ожидается вердикт М6</Text>;
  }
  const passed = decision.verdict === "pass";
  return (
    <Stack gap="xs" align="flex-start">
      <Badge color={passed ? "green" : "red"} tt="none">
        {passed ? "Зачёт" : "Незачёт"}
      </Badge>
      {!passed && (
        <Table aria-label="Причины незачёта" fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th scope="col">Сработавшее правило</Table.Th>
              <Table.Th scope="col">Требование</Table.Th>
              <Table.Th scope="col">Факт</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {decision.reasons.map(({ rule, required, actual }) => (
              <Table.Tr key={rule}>
                <Table.Th scope="row">{ruleNames[rule]}</Table.Th>
                <Table.Td>
                  {rule === "min_confirmed_fraction" && "Не менее "}
                  {ruleValue(required)}
                </Table.Td>
                <Table.Td>{ruleValue(actual)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Stack>
  );
}
