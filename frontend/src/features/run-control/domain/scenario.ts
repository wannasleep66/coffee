import type { Simulation } from "./settings";

type WithoutBus<T> = T extends unknown ? Omit<T, "bus_id"> : never;
export type ScenarioEvent = WithoutBus<Simulation["scenario"][number]>;
export type EventKind = ScenarioEvent["kind"];

export function newEvent(kind: EventKind, scenario_id: string): ScenarioEvent {
  switch (kind) {
    case "traffic":
      return {
        kind,
        scenario_id,
        offset_s: 0,
        duration_s: 60,
        speed_factor: 0.5,
      };
    case "early":
      return { kind, scenario_id, visit_id: "", advance_s: 60 };
    case "late":
      return { kind, scenario_id, visit_id: "", delay_s: 60 };
    case "detour":
      return { kind, scenario_id };
    case "gps_loss":
      return { kind, scenario_id, offset_s: 0, duration_s: 30 };
    case "gps_noise":
      return {
        kind,
        scenario_id,
        offset_s: 0,
        duration_s: 30,
        max_offset_m: 20,
      };
    case "gps_outlier":
      return { kind, scenario_id, offset_s: 0, offset_m: 100 };
  }
}

export function eventProblem(
  event: ScenarioEvent,
  visits: readonly { visit_id: string }[],
  busEvents: readonly ScenarioEvent[],
) {
  if (
    "offset_s" in event &&
    !(Number.isFinite(event.offset_s) && event.offset_s >= 0)
  )
    return "Начало события должно быть неотрицательным числом секунд.";
  if ("duration_s" in event && !positive(event.duration_s))
    return "Длительность должна быть больше нуля.";
  if ("visit_id" in event && !visits.some((v) => v.visit_id === event.visit_id))
    return "Выберите посещение остановки из расписания назначенного рейса.";
  if (
    "visit_id" in event &&
    busEvents.some(
      (other) =>
        other.scenario_id !== event.scenario_id &&
        "visit_id" in other &&
        other.visit_id === event.visit_id,
    )
  )
    return "Для одного посещения можно задать только одно отклонение от расписания.";
  switch (event.kind) {
    case "traffic":
      if (!(event.speed_factor > 0 && event.speed_factor < 1))
        return "Коэффициент скорости должен быть больше 0 и меньше 1.";
      break;
    case "early":
      if (!positive(event.advance_s))
        return "Опережение должно быть больше нуля.";
      break;
    case "late":
      if (!positive(event.delay_s)) return "Опоздание должно быть больше нуля.";
      break;
    case "detour":
      if (
        "exit_node_id" in event &&
        !(
          Number.isSafeInteger(event.exit_node_id) &&
          Number.isSafeInteger(event.rejoin_node_id)
        )
      )
        return "Укажите целые ID узлов съезда и возврата.";
      break;
    case "gps_noise":
      if (!positive(event.max_offset_m))
        return "Максимальное смещение должно быть больше нуля.";
      break;
    case "gps_outlier":
      if (!positive(event.offset_m))
        return "Смещение выброса должно быть больше нуля.";
      break;
  }
}

function positive(value: number) {
  return Number.isFinite(value) && value > 0;
}
