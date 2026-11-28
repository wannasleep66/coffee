import { rqClient } from "@/shared/api/instance";

export function useDetectedEvents(
  runId: string,
  options: {
    tripId?: string;
    enabled?: boolean;
    refetchInterval?: number | false;
  } = {},
) {
  return rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/datasets/detected-events",
    {
      params: {
        path: { run_id: runId },
        query: { run_trip_id: options.tripId },
      },
      headers: { Accept: "application/json" },
    },
    {
      enabled: options.enabled,
      refetchInterval: options.refetchInterval,
      select(data) {
        if (!Array.isArray(data))
          throw new Error("Сервер вернул события в неизвестном формате.");
        return data;
      },
    },
  );
}
