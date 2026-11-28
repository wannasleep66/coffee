import type { RunSchemas } from "@/shared/api/schema";
export const eventNames: Record<RunSchemas["EventKind"], string> = {
  deviation: "Сход с трассы",
  early: "Ранний проезд",
  late: "Опоздание",
  missed_stop: "Пропуск остановки",
  gps_gap: "Потеря GPS",
};
