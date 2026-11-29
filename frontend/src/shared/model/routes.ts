type MapEvent = { event_id: string; started_at: string };

function summaryFor(runId: string) {
  return `/internal/runs/${encodeURIComponent(runId)}/summary`;
}

function observationFor(runId: string, params = new URLSearchParams()) {
  const search = new URLSearchParams(params);
  search.delete("run_id");
  if (search.has("at") || search.get("mode") === "replay") {
    search.delete("view");
    return `/internal/archive/${encodeURIComponent(runId)}/recording?${search}`;
  }
  search.set("view", "map");
  return summaryFor(runId) + "?" + search;
}

export const routes = {
  public: "/",
  internal: "/internal",
  plan: "/internal/plan",
  overview: "/internal/summary",
  live: "/internal/live",
  runControl: "/internal/runs",
  repeatFor(runId: string) {
    return "/internal/runs?" + new URLSearchParams({ source_run_id: runId });
  },
  trackImport: "/internal/archive?mode=import",
  archive: "/internal/archive",
  recording: "/internal/archive/:runId/recording",
  archiveFor(runId: string, listParams?: URLSearchParams) {
    const params = new URLSearchParams(listParams);
    params.set("run_id", runId);
    return "/internal/archive?" + params;
  },
  analytics: "/internal/analytics",
  summary: "/internal/runs/:runId/summary",
  summaryFor,
  observationFor,
  tripReport: "/internal/runs/:runId/trips/:runTripId/report",
  reportFor(runId: string, runTripId: string) {
    return `/internal/runs/${encodeURIComponent(runId)}/trips/${encodeURIComponent(runTripId)}/report`;
  },
  liveFor(runId: string, runTripId?: string) {
    const params = new URLSearchParams();
    if (runTripId) params.set("run_trip_id", runTripId);
    return observationFor(runId, params);
  },
  eventOnMap(runId: string, runTripId: string, event: MapEvent) {
    return observationFor(
      runId,
      new URLSearchParams({
        run_trip_id: runTripId,
        event_id: event.event_id,
        at: event.started_at,
      }),
    );
  },
  comparisonFor(runId: string, tripId: string, busId: string) {
    return (
      "/internal/analytics?" +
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
      run_trip_id: event.run_trip_id,
      mode: "replay",
      at: event.started_at,
    });
    if (!("scenario_id" in event)) params.set("event_id", event.event_id);
    else if (event.kind === "gps_loss") params.set("focus", "gap");
    return observationFor(event.run_id, params);
  },
  recordingFor(runId: string, runTripId?: string) {
    const params = new URLSearchParams({ mode: "replay" });
    if (runTripId) params.set("run_trip_id", runTripId);
    return observationFor(runId, params);
  },
};

export function readMapLink(params: URLSearchParams) {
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
  if (params.has("run_trip_id") && !tripId) return null;
  const completeEvent = eventId && tripId && at !== null;
  if (params.has("event_id") && !completeEvent) return null;
  const focus = params.get("focus");
  if (focus !== null && (focus !== "gap" || !tripId || at === null || eventId))
    return null;
  return {
    tripId,
    eventId,
    at,
    focusGap: focus === "gap",
    replay: mode === "replay",
  };
}
export type MapLink = NonNullable<ReturnType<typeof readMapLink>>;
