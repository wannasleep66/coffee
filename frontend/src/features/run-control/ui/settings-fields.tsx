import { Checkbox, TextInput, Stack } from "@mantine/core";
import type { Motion, Rules } from "../domain/settings";

type Field = { label: string; unit?: "км" | "км/ч" };

const motionFields: Record<keyof Motion, Field> = {
  gps_interval_s: { label: "Интервал измерений GPS, с" },
  max_speed_mps: { label: "Максимальная скорость", unit: "км/ч" },
  acceleration_mps2: { label: "Ускорение, м/с²" },
  braking_mps2: { label: "Торможение, м/с²" },
  dwell_s: { label: "Стоянка, с" },
  speed_variation_mps: { label: "Разброс скорости", unit: "км/ч" },
  gps_jitter_m: { label: "Разброс координат GPS", unit: "км" },
};
const ruleFields = {
  route_tolerance_m: { label: "Допустимое отклонение от маршрута", unit: "км" },
  stop_radius_m: { label: "Радиус остановки", unit: "км" },
  max_gps_gap_s: { label: "Максимальный разрыв GPS, с" },
  early_tolerance_s: { label: "Допустимое опережение, с" },
  late_tolerance_s: { label: "Допустимое опоздание, с" },
  min_confirmed_fraction: {
    label: "Минимальная доля подтверждённых остановок (0–1)",
  },
  match_tolerance_s: { label: "Допуск сопоставления событий, с" },
} satisfies Record<string, Field>;

export function NumberField({
  label,
  unit,
  value,
  change,
}: Field & {
  value: number;
  change: (value: number) => void;
}) {
  const scale = unit === "км" ? 0.001 : unit === "км/ч" ? 3.6 : 1;
  const displayed = unit ? Number((value * scale).toPrecision(15)) : value;
  return (
    <TextInput
      type="number"
      step="any"
      label={unit ? `${label}, ${unit}` : label}
      value={Number.isFinite(displayed) ? displayed : ""}
      onChange={(e) => change(e.currentTarget.valueAsNumber / scale)}
    />
  );
}

function NumericFields<K extends string>({
  value,
  fields,
  change,
}: {
  value: Record<NoInfer<K>, number>;
  fields: Record<K, Field>;
  change: (key: K, value: number) => void;
}) {
  return (Object.keys(fields) as K[]).map((key) => (
    <NumberField
      key={key}
      {...fields[key]}
      value={value[key]}
      change={(v) => change(key, v)}
    />
  ));
}
export function MotionFields({
  value,
  onChange,
}: {
  value: Motion;
  onChange: (v: Motion) => void;
}) {
  return (
    <Stack gap="xs">
      <NumericFields
        fields={motionFields}
        value={value}
        change={(key, v) => onChange({ ...value, [key]: v })}
      />
    </Stack>
  );
}
export function RulesFields({
  value,
  onChange,
}: {
  value: Rules;
  onChange: (v: Rules) => void;
}) {
  return (
    <Stack gap="xs">
      <NumericFields
        fields={ruleFields}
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
  );
}
