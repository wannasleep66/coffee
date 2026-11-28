import { fetchClient } from "@/shared/api/instance";
import { readSnapshot, type LiveRun } from "../domain/live-run";

export async function loadRun(
  runId: string,
  signal: AbortSignal,
  prior?: LiveRun,
  historyFrom?: string,
) {
  const params = { path: { run_id: runId } };
  const [detailResult, liveResult] = await Promise.all([
    fetchClient.GET("/api/runs/{run_id}", { params, signal }),
    fetchClient.GET("/api/runs/{run_id}/live", { params, signal }),
  ]);
  if (
    [detailResult, liveResult].some(
      ({ response, error }) =>
        response.status === 404 &&
        error &&
        typeof error === "object" &&
        "code" in error &&
        error.code === "run_not_found",
    )
  )
    return null;
  const detail = detailResult.data;
  const live = liveResult.data;
  if (!detail || !live)
    throw new Error("Не удалось получить состояние прогона.");
  const from = historyFrom ?? detail.recorded_from;
  const end = Math.max(
    Date.parse(live.summary.simulation_at),
    Date.parse(detail.recorded_to ?? live.summary.simulation_at),
  );
  // History is half-open. Include the measurement at the snapshot time.
  const to = new Date(end + 1).toISOString();
  let history;
  if (from && Date.parse(from) <= end) {
    const response = await fetchClient.GET("/api/runs/{run_id}/history", {
      params: { ...params, query: { from, to } },
      signal,
    });
    if (!response.data) throw new Error("Не удалось догрузить GPS-треки.");
    history = response.data;
  }
  return readSnapshot(
    live,
    history,
    detail.rules.max_gps_gap_s * 1000,
    prior,
    detail,
  );
}
