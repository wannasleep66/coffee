import { Stack, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const labels = {
  confirmed: "Подтверждено",
  pending: "Ожидается",
  missed: "Пропуск",
  unconfirmed: "Нет GPS",
};
const number = new Intl.NumberFormat("ru-RU", {
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});
export function ScheduleChart({
  visits,
  rules,
  names,
}: {
  visits: RunSchemas["VisitResult"][];
  rules?: RunSchemas["Rules"];
  names: Map<string, string>;
}) {
  const limit = visits.reduce(
    (max, v) => Math.max(max, Math.abs(v.delta_s ?? 0)),
    Math.max(1, rules?.early_tolerance_s ?? 0, rules?.late_tolerance_s ?? 0),
  );
  const y = (seconds: number) => 62 - (seconds / limit) * 48;
  const width = Math.max(320, visits.length * 54);
  return (
    <Stack gap="xs">
      <Title order={3} size="h5">
        Отклонения по расписанию
      </Title>
      {!visits.length ? (
        <Text>Нет плановых посещений.</Text>
      ) : (
        <>
          {rules && (
            <Text size="xs">
              Допуск −{rules.early_tolerance_s} / +{rules.late_tolerance_s} с
            </Text>
          )}
          <div style={{ overflowX: "auto" }}>
            <svg
              viewBox={`0 0 ${width} 142`}
              style={{
                width: "100%",
                minWidth: width === 320 ? undefined : width,
              }}
              role="img"
              aria-label="Отклонения и пропуски по остановкам"
            >
              <line
                x1="0"
                x2={width}
                y1={y(0)}
                y2={y(0)}
                stroke="var(--mantine-color-gray-5)"
              />
              {rules &&
                [-rules.early_tolerance_s, rules.late_tolerance_s].map(
                  (s, i) => (
                    <line
                      key={i}
                      x1="0"
                      x2={width}
                      y1={y(s)}
                      y2={y(s)}
                      stroke="var(--mantine-color-orange-text)"
                      strokeDasharray="4 3"
                    />
                  ),
                )}
              {visits.map((v, i) => {
                const x = ((i + 0.5) * width) / visits.length;
                const delta = v.delta_s;
                const name = names.get(v.visit_id) ?? v.stop_id;
                const mark = {
                  pending: "–",
                  missed: "×",
                  unconfirmed: "◇",
                  confirmed: "•",
                }[v.status];
                const violation =
                  v.schedule_status === "early" || v.schedule_status === "late";
                return (
                  <g key={v.visit_id}>
                    <title>
                      {i + 1}. {name} · {labels[v.status]}
                      {delta !== null && " · " + number.format(delta) + " с"}
                    </title>
                    {delta !== null && delta !== 0 ? (
                      <rect
                        x={x - 6}
                        y={Math.min(y(0), y(delta))}
                        width={12}
                        height={Math.max(1, Math.abs(y(delta) - y(0)))}
                        rx="2"
                        fill={
                          violation
                            ? "var(--mantine-color-red-7)"
                            : "var(--mantine-color-blue-7)"
                        }
                      />
                    ) : (
                      <text
                        x={x}
                        y={y(0) + 5}
                        textAnchor="middle"
                        fill={
                          v.status === "missed"
                            ? "var(--mantine-color-red-text)"
                            : "currentColor"
                        }
                      >
                        {mark}
                      </text>
                    )}
                    <text
                      x={x}
                      y="134"
                      textAnchor="middle"
                      fontSize="10"
                      fill="currentColor"
                    >
                      {name.length > 9 ? name.slice(0, 8) + "…" : name}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
          <Text size="xs">◇ Нет GPS · × Пропуск · – Ожидается</Text>
          <details>
            <summary>Значения по остановкам</summary>
            {visits.map((v, i) => (
              <Text key={v.visit_id} size="xs">
                {i + 1}. {names.get(v.visit_id) ?? v.stop_id} ·{" "}
                {labels[v.status]}
                {v.delta_s !== null && " · " + number.format(v.delta_s) + " с"}
              </Text>
            ))}
          </details>
        </>
      )}
    </Stack>
  );
}
