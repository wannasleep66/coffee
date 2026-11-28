import type { RunSchemas } from "@/shared/api/schema";

export const states = {
  running: "Активен",
  completed: "Завершён",
  stopped: "Остановлен",
  failed: "Ошибка",
} satisfies Record<RunSchemas["RunState"], string>;
