import type { RunSchemas } from "@/shared/api/schema";
import { useQuery, type QueryClient } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";

function stopVisitsOptions(runId: string, stopId: string) {
  return rqClient.queryOptions(
    "get",
    "/api/runs/{run_id}/stops/{stop_id}/visits",
    {
      params: { path: { run_id: runId, stop_id: stopId } },
    },
  );
}

export function useStopVisits(runId: string, stopId: string, running: boolean) {
  return useQuery({
    ...stopVisitsOptions(runId, stopId),
    refetchInterval: running ? 5000 : false,
    select: (rows) =>
      rows.toSorted(
        (a, b) =>
          Date.parse(a.visit.planned_at) - Date.parse(b.visit.planned_at) ||
          a.run_trip_id.localeCompare(b.run_trip_id) ||
          a.visit.visit_id.localeCompare(b.visit.visit_id),
      ),
  });
}

export function updateStopVisit(
  queries: QueryClient,
  runId: string,
  tripId: string,
  visit: RunSchemas["VisitResult"],
  inSequence: boolean,
) {
  const { queryKey } = stopVisitsOptions(runId, visit.stop_id);
  if (inSequence) {
    queries.setQueryData<RunSchemas["StopPassage"][]>(queryKey, (rows) =>
      rows?.map((row) => {
        const sameVisit =
          row.run_trip_id === tripId && row.visit.visit_id === visit.visit_id;
        return sameVisit ? { ...row, visit } : row;
      }),
    );
  }
  void queries.invalidateQueries({ queryKey });
}
