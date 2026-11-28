import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { rqClient } from "@/shared/api/instance";

export const states = {
  running: "Идёт",
  completed: "Завершён",
  stopped: "Остановлен",
  failed: "Ошибка",
};
export const sources = { simulation: "Симуляция", import: "Импорт" };
export const kinds = {
  traffic: "Пробка",
  early: "Опережение",
  late: "Опоздание",
  detour: "Объезд",
  gps_loss: "Потеря GPS",
  gps_noise: "Шум GPS",
  gps_outlier: "Выброс GPS",
};

const schema = z.object({
  created_from: z.iso.datetime({ offset: true }).optional(),
  created_to: z.iso.datetime({ offset: true }).optional(),
  route_id: z.string().min(1).optional(),
  bus_id: z.string().min(1).optional(),
  bus_count: z.coerce.number().int().nonnegative().optional(),
  state: z.enum(["running", "completed", "stopped", "failed"]).optional(),
  source: z.enum(["simulation", "import"]).optional(),
  scenario_kind: z
    .enum([
      "traffic",
      "early",
      "late",
      "detour",
      "gps_loss",
      "gps_noise",
      "gps_outlier",
    ])
    .optional(),
});
export type ArchiveFilters = z.output<typeof schema>;

export function useRunArchive() {
  const [params, setParams] = useSearchParams();
  const values: Record<string, string> = {};
  params.forEach((value, key) => {
    values[key] = value;
  });
  const parsed = schema.safeParse(values);
  const filters = parsed.data ?? {};
  const cursor = params.get("cursor") || undefined;
  const result = rqClient.useQuery(
    "get",
    "/api/runs",
    { params: { query: { ...filters, cursor } } },
    { enabled: parsed.success },
  );
  function search(values: ArchiveFilters) {
    const next = new URLSearchParams();
    for (const [key, value] of Object.entries(values))
      if (value !== undefined) next.set(key, String(value));
    setParams(next);
  }
  return {
    filters,
    cursor,
    items: parsed.success ? result.data?.items : undefined,
    pending: parsed.success && result.isPending,
    invalid: !parsed.success,
    error: result.isError,
    reload: result.refetch,
    search,
    hasNext: parsed.success && Boolean(result.data?.next_cursor),
    next() {
      if (result.data?.next_cursor) {
        const next = new URLSearchParams(params);
        next.set("cursor", result.data.next_cursor);
        setParams(next);
      }
    },
  };
}
