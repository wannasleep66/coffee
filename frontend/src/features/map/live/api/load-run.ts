import { fetchClient } from "@/shared/api/instance";
import { readSnapshot, type LiveRun } from "../domain/live-run";

export async function loadRun(
  runId: string,
  signal: AbortSignal,
  prior?: LiveRun,
  historyFrom?: string,
) {
  const params = { path: { run_id: runId } };
  const [{ data: detail }, { data: live }] = await Promise.all([
    fetchClient.GET("/api/runs/{run_id}", { params, signal }),
    fetchClient.GET("/api/runs/{run_id}/live", { params, signal }),
  ]);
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
