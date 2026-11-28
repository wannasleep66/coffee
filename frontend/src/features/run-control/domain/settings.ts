import type { paths } from "@/shared/api/schema";

type Content = paths["/api/runs"]["post"]["requestBody"]["content"];
export type Simulation = Extract<
  Content["application/json"],
  { assignments: unknown }
>;
export type Assignment = Simulation["assignments"][number];
export type Rules = Simulation["rules"];
export type Motion = Simulation["motion"];
export type TrackImport = Omit<Content["multipart/form-data"], "file"> & {
  file: File;
};

export const defaultRules: Rules = {
  route_tolerance_m: 50,
  stop_radius_m: 25,
  max_gps_gap_s: 30,
  early_tolerance_s: 60,
  late_tolerance_s: 120,
  min_confirmed_fraction: 1,
  match_tolerance_s: 15,
  fail_on_deviation: true,
  fail_on_schedule_violation: true,
};
export const defaultMotion: Motion = {
  gps_interval_s: 5,
  max_speed_mps: 12,
  acceleration_mps2: 1,
  braking_mps2: 1.5,
  dwell_s: 15,
  speed_variation_mps: 0.5,
  gps_jitter_m: 0,
};

export function emptyAssignment(busId: string): Assignment {
  return {
    bus_id: busId,
    trip_id: "",
    plan_version: "",
    repeat_forever: false,
  };
}

export function assignmentReady(assignment: Assignment) {
  return Boolean(
    assignment.bus_id.trim() && assignment.trip_id && assignment.plan_version,
  );
}

export function assignmentProblem(assignments: Assignment[]) {
  if (!assignments.length || !assignments.every(assignmentReady))
    return "Укажите автобус и рейс для каждого назначения.";
  if (
    new Set(assignments.map((a) => a.bus_id.trim())).size !== assignments.length
  )
    return "У каждого автобуса должен быть свой идентификатор.";
}

export function parameterProblem(motion: Motion, rules: Rules) {
  if (
    ![...Object.values(rules), ...Object.values(motion)].every(
      (value) =>
        typeof value === "boolean" || (Number.isFinite(value) && value >= 0),
    )
  )
    return "Введите конечные неотрицательные значения для всех параметров.";
  if (
    [
      motion.gps_interval_s,
      motion.max_speed_mps,
      motion.acceleration_mps2,
      motion.braking_mps2,
      rules.route_tolerance_m,
      rules.stop_radius_m,
      rules.max_gps_gap_s,
    ].includes(0)
  )
    return "Интервал GPS, скорость, ускорение, торможение, допуски расстояния и разрыв GPS должны быть больше нуля.";
  if (rules.min_confirmed_fraction > 1)
    return "Доля подтверждённых остановок должна быть от 0 до 1.";
}

export function settingsProblem(settings: Simulation) {
  return (
    assignmentProblem(settings.assignments) ??
    parameterProblem(settings.motion, settings.rules)
  );
}
