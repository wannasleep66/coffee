type MapEvent = { event_id: string; started_at: string };

export const routes = {
  plan: "/",
  overview: "/summary",
  live: "/live",
  runControl: "/runs",
  repeatFor(runId: string) {
    return "/runs?" + new URLSearchParams({ source_run_id: runId });
  },
  trackImport: "/archive?mode=import",
  archive: "/archive",
  archiveFor(runId: string, listParams?: URLSearchParams) {
    const params = new URLSearchParams(listParams);
    params.set("run_id", runId);
    return "/archive?" + params;
  },
  analytics: "/analytics",
  summary: "/runs/:runId/summary",
  summaryFor(runId: string) {
    return `/runs/${encodeURIComponent(runId)}/summary`;
  },
  tripReport: "/runs/:runId/trips/:runTripId/report",
  reportFor(runId: string, runTripId: string) {
    return `/runs/${encodeURIComponent(runId)}/trips/${encodeURIComponent(runTripId)}/report`;
  },
  liveFor(runId: string, runTripId?: string) {
    const params = new URLSearchParams({ run_id: runId });
    if (runTripId) params.set("run_trip_id", runTripId);
    return "/live?" + params;
  },
  eventOnMap(runId: string, runTripId: string, event: MapEvent) {
    return (
      "/live?" +
      new URLSearchParams({
        run_id: runId,
        run_trip_id: runTripId,
        event_id: event.event_id,
        at: event.started_at,
      })
    );
  },
  comparisonFor(runId: string, tripId: string, busId: string) {
    return (
      "/analytics?" +
      new URLSearchParams({
        run_id: runId,
        bus_id: busId,
        execution: tripId,
        view: "comparison",
      })
    );
  },
  intervalOnMap(
    event: MapEvent & {
      run_id: string;
      run_trip_id: string;
      kind: string;
      scenario_id?: string | null;
    },
  ) {
    const params = new URLSearchParams({
      run_id: event.run_id,
      run_trip_id: event.run_trip_id,
      mode: "replay",
      at: event.started_at,
    });
    if (!("scenario_id" in event)) params.set("event_id", event.event_id);
    else if (event.kind === "gps_loss") params.set("focus", "gap");
    return "/live?" + params;
  },
  recordingFor(runId: string, runTripId?: string) {
    const params = new URLSearchParams({ run_id: runId, mode: "replay" });
    if (runTripId) params.set("run_trip_id", runTripId);
    return "/live?" + params;
  },
};

export function readMapLink(params: URLSearchParams) {
  const runId = params.get("run_id")?.trim() || null;
  const tripId = params.get("run_trip_id")?.trim() || null;
  const eventId = params.get("event_id")?.trim() || null;
  const time = params.get("at");
  const at = time === null ? null : Date.parse(time);
  const mode = params.get("mode");
  const zonedTimestamp =
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/i;
  if (time !== null && (!zonedTimestamp.test(time) || !Number.isFinite(at)))
    return null;
  if (mode !== null && mode !== "replay") return null;
  if (!runId && (tripId || mode || time !== null)) return null;
  if (params.has("run_trip_id") && !tripId) return null;
  const completeEvent = eventId && tripId && at !== null;
  if (params.has("event_id") && !completeEvent) return null;
  const focus = params.get("focus");
  if (focus !== null && (focus !== "gap" || !tripId || at === null || eventId))
    return null;
  return {
    runId,
    tripId,
    eventId,
    at,
    focusGap: focus === "gap",
    replay: mode === "replay",
  };
}
export type MapLink = NonNullable<ReturnType<typeof readMapLink>>;
