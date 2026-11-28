import { z } from "zod";

const validation = z.object({
  detail: z.array(
    z.object({
      loc: z.array(z.union([z.number(), z.string()])),
      msg: z.string(),
      type: z.string().optional(),
    }),
  ),
});
const reasons: Record<string, string> = {
  invalid_track:
    "Файл должен содержать непустой JSON-массив корректных GPS-наблюдений в хронологическом порядке.",
  plan_version_mismatch:
    "Версия плана изменилась. Обновите список рейсов и выберите рейс снова.",
  trip_not_found: "Рейс отсутствует в каталоге. Обновите список рейсов.",
  run_state_conflict: "Прогон уже завершён.",
  invalid_scenario:
    "Проверьте назначения событий, посещения остановок и пересечения объездов одного автобуса.",
  invalid_detour_nodes:
    "Проверьте узлы съезда и возврата для выбранного направления.",
  detour_not_available:
    "Для выбранного направления и узлов не удалось построить объезд.",
  invalid_assignment: "Проверьте назначения автобусов.",
  route_not_closed: "Бесконечный повтор доступен для замкнутой трассы.",
  run_not_found: "Прогон не найден.",
};

export function commandError(error: unknown) {
  const issue = validation.safeParse(error);
  if (issue.success)
    return [
      ...new Set(
        issue.data.detail.map(({ loc, msg, type }) => {
          if (
            type === "extra_forbidden" &&
            loc.at(-3) === "assignments" &&
            loc.at(-1) === "repeat_forever"
          )
            return "Эта версия сервера не поддерживает повтор кругов. Для разового рейса отключите повтор в окне «Маршруты и рейсы».";
          return loc.slice(1).join(".") + " — " + msg;
        }),
      ),
    ].join("\n");
  const domain = z.object({ code: z.string() }).safeParse(error);
  if (domain.success) return reasons[domain.data.code] ?? domain.data.code;
  if (error instanceof Error) return error.message;
  return "Не удалось получить ответ сервера.";
}
