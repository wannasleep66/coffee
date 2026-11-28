import { Badge, Group, Stack, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const ruleNames = {
  min_confirmed_fraction: "Доля подтверждённых посещений",
  fail_on_deviation: "Сход с трассы",
  fail_on_schedule_violation: "Нарушено расписание",
} satisfies Record<RunSchemas["Reason"]["rule"], string>;

const pendingLabels = {
  scheduled: "Рейс запланирован",
  running: "Рейс выполняется",
  completed: "Рейс завершён",
  interrupted: "Рейс прерван",
  failed: "Рейс завершился с ошибкой",
};
const percent = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  maximumSignificantDigits: 17,
});
const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
function ruleValue(value: number | boolean) {
  return typeof value === "boolean"
    ? value
      ? "да"
      : "нет"
    : percent.format(value);
}

export function TripVerdict({
  decision,
  state,
  report,
}: {
  decision: RunSchemas["Decision"] | null;
  state?: RunSchemas["TripState"];
  report?: RunSchemas["Report"];
}) {
  if (!decision)
    return (
      <Text role="status">
        {state && pendingLabels[state] + ". "}Итоговый зачёт пока недоступен.
      </Text>
    );
  const passed = decision.verdict === "pass";
  return (
    <Stack gap="xs">
      <Group gap="xs">
        <Badge radius="sm" variant="light" color={passed ? "green" : "red"}>
          {passed ? "Зачёт" : "Незачёт"}
        </Badge>
        {report && (
          <Badge radius="sm" color="gray" variant="light">
            {report.stops.confirmed_count} из {report.stops.planned_count}{" "}
            посещений · {percent.format(report.stops.confirmed_fraction)}
          </Badge>
        )}
      </Group>
      {decision.reasons.length > 0 && (
        <Title order={3} size="h4">
          Почему рейс не зачтён
        </Title>
      )}
      {decision.reasons.map(
        ({ rule, required, actual, event_ids, visit_ids }) => (
          <div key={rule}>
            <Text size="sm" fw={650}>
              {ruleNames[rule]}
            </Text>
            <Text size="sm">
              {rule === "min_confirmed_fraction" ? "Минимум" : "Требование"} —{" "}
              {ruleValue(required)} · факт — {ruleValue(actual)}
            </Text>
            {report &&
              rule === "fail_on_deviation" &&
              report.episodes
                .filter((e) => event_ids.includes(e.event_id))
                .map((e) => (
                  <Text size="sm" key={e.event_id}>
                    Удаление {number.format(e.max_distance_m)} м при допуске{" "}
                    {number.format(report.rules.route_tolerance_m)} м.
                  </Text>
                ))}
            {report && rule === "fail_on_schedule_violation" && (
              <>
                <Text size="sm">
                  Допуск опережения{" "}
                  {number.format(report.rules.early_tolerance_s)} с · опоздания{" "}
                  {number.format(report.rules.late_tolerance_s)} с.
                </Text>
                {report.stops.visits
                  .filter(
                    (v) => visit_ids.includes(v.visit_id) && v.delta_s !== null,
                  )
                  .map((v) => (
                    <Text size="sm" key={v.visit_id}>
                      {v.stop_id} · {v.delta_s! > 0 ? "+" : ""}
                      {number.format(v.delta_s!)} с
                    </Text>
                  ))}
              </>
            )}
          </div>
        ),
      )}
    </Stack>
  );
}
