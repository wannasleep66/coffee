import { Checkbox, TextInput, Stack } from "@mantine/core";
import type { Motion, Rules } from "../domain/settings";

const motionLabels: Record<keyof Motion, string> = {
  gps_interval_s: "Интервал измерений GPS, с",
  max_speed_mps: "Максимальная скорость, м/с",
  acceleration_mps2: "Ускорение, м/с²",
  braking_mps2: "Торможение, м/с²",
  dwell_s: "Стоянка, с",
  speed_variation_mps: "Разброс скорости, м/с",
  gps_jitter_m: "Разброс координат GPS, м",
};
const ruleLabels = {
  route_tolerance_m: "Допустимое отклонение от маршрута, м",
  stop_radius_m: "Радиус остановки, м",
  max_gps_gap_s: "Максимальный разрыв GPS, с",
  early_tolerance_s: "Допустимое опережение, с",
  late_tolerance_s: "Допустимое опоздание, с",
  min_confirmed_fraction: "Минимальная доля подтверждённых остановок (0–1)",
  match_tolerance_s: "Допуск сопоставления событий, с",
};
function NumericFields<K extends string>({
  value,
  labels,
  change,
}: {
  value: Record<NoInfer<K>, number>;
  labels: Record<K, string>;
  change: (key: K, value: number) => void;
}) {
  return (Object.keys(labels) as K[]).map((key) => (
    <TextInput
      type="number"
      step="any"
      key={key}
      label={labels[key]}
      value={Number.isFinite(value[key]) ? value[key] : ""}
      onChange={(e) => change(key, e.currentTarget.valueAsNumber)}
    />
  ));
}
export function MotionFields({
  value,
  onChange,
  expanded = false,
}: {
  expanded?: boolean;
  value: Motion;
  onChange: (v: Motion) => void;
}) {
  return (
    <details open={expanded || undefined}>
      <summary>Движение и измерения</summary>
      <Stack gap="xs">
        <NumericFields
          labels={motionLabels}
          value={value}
          change={(key, v) => onChange({ ...value, [key]: v })}
        />
      </Stack>
    </details>
  );
}
export function RulesFields({
  value,
  onChange,
  expanded = false,
}: {
  expanded?: boolean;
  value: Rules;
  onChange: (v: Rules) => void;
}) {
  return (
    <details open={expanded || undefined}>
      <summary>Правила проверки</summary>
      <Stack gap="xs">
        <NumericFields
          labels={ruleLabels}
          value={value}
          change={(key, v) => onChange({ ...value, [key]: v })}
        />
        <Checkbox
          label="Не засчитывать рейс при сходе с маршрута"
          checked={value.fail_on_deviation}
          onChange={(e) =>
            onChange({ ...value, fail_on_deviation: e.currentTarget.checked })
          }
        />
        <Checkbox
          label="Не засчитывать рейс при нарушении расписания"
          checked={value.fail_on_schedule_violation}
          onChange={(e) =>
            onChange({
              ...value,
              fail_on_schedule_violation: e.currentTarget.checked,
            })
          }
        />
      </Stack>
    </details>
  );
}
