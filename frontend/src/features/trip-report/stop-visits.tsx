import { Stack, Table, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";
import { visitLabel } from "./visit-label";
import classes from "./stop-visits.module.css";

const delta = new Intl.NumberFormat("ru-RU", {
  signDisplay: "exceptZero",
  maximumFractionDigits: 2,
});
const percent = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  maximumFractionDigits: 1,
});

export function StopVisits({
  stops,
  rules,
  showFraction,
  plan,
}: {
  stops: RunSchemas["StopResult"];
  rules: RunSchemas["Rules"];
  showFraction: boolean;
  plan?: RunSchemas["PlanSnapshot"];
}) {
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: plan?.timezone,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const results = new Map(stops.visits.map((visit) => [visit.visit_id, visit]));
  const visits = plan
    ? plan.visits.toSorted((a, b) => a.position - b.position)
    : stops.visits.toSorted(
        (a, b) => Date.parse(a.planned_at) - Date.parse(b.planned_at),
      );
  return (
    <Stack gap="xs" className={classes.StopVisits}>
      <Title order={3}>Расписание и посещения</Title>
      {showFraction && (
        <Text size="sm">
          <strong>
            {stops.confirmed_count} из {stops.planned_count} посещений ·{" "}
            {percent.format(stops.confirmed_fraction)}
          </strong>
        </Text>
      )}
      <Text size="xs" c="dimmed">
        Допуск по расписанию −{rules.early_tolerance_s} / +
        {rules.late_tolerance_s} с{plan && " · " + plan.timezone}
      </Text>
      <Table.ScrollContainer minWidth={510} type="native">
        <Table aria-label="Посещения остановок">
          <Table.Thead>
            <Table.Tr>
              {["Остановка", "План", "Факт", "Δ, мин", "Статус"].map(
                (label) => (
                  <Table.Th key={label}>{label}</Table.Th>
                ),
              )}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {visits.map((row) => {
              const visit = results.get(row.visit_id);
              return (
                <Table.Tr key={row.visit_id}>
                  <Table.Td>
                    {"stop_name" in row ? String(row.stop_name) : row.stop_id}
                  </Table.Td>
                  <Table.Td>
                    <time dateTime={row.planned_at} title={row.planned_at}>
                      {time.format(Date.parse(row.planned_at))}
                    </time>
                  </Table.Td>
                  <Table.Td>
                    {visit?.observed_at ? (
                      <time
                        dateTime={visit.observed_at}
                        title={visit.observed_at}
                      >
                        {time.format(Date.parse(visit.observed_at))}
                      </time>
                    ) : (
                      "—"
                    )}
                  </Table.Td>
                  <Table.Td>
                    {visit?.delta_s != null
                      ? delta.format(visit.delta_s / 60)
                      : "—"}
                  </Table.Td>
                  <Table.Td>{visitLabel(visit)}</Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  );
}
