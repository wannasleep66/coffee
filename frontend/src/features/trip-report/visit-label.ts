import type { RunSchemas } from "@/shared/api/schema";

export function visitLabel(visit?: RunSchemas["VisitResult"]) {
  if (!visit || visit.status === "pending") return "Ожидается";
  if (visit.status === "unconfirmed") return "Не подтверждён · GPS";
  if (visit.status === "missed") return "Пропущен";
  if (visit.schedule_status === "early") return "Раньше допуска";
  if (visit.schedule_status === "late") return "Позже допуска";
  return "Подтверждён";
}
