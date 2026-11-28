import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchClient, rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { Focusable } from "@/shared/ui/map";
import { MapLayers } from "../ui/map-layers";
import { type LiveRun, readSnapshot } from "./domain/live-run";
import { mapPlans } from "./model/use-live-plans";
import { BusMarkers } from "./ui/events/map-markers";
import { LiveLayers } from "./ui/live-layers";

export function RunMapPreview({
  snapshot,
  plans,
  selectBus,
  focus = "run",
}: {
  snapshot: RunSchemas["Live"];
  plans: RunSchemas["PlanSnapshot"][];
  focus?: "initial" | "run" | "none";
  selectBus?: (bus: RunSchemas["LiveBus"]) => void;
}) {
  const id = snapshot.summary.run_id;
  const running = snapshot.summary.state === "running";
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    {
      params: { path: { run_id: id } },
    },
    { refetchInterval: running ? 5000 : false },
  );
  const layout = useMemo(() => mapPlans(plans), [plans]);
  const from = detail.data?.recorded_from;
  const startAt = Date.parse(from ?? "");
  const end = Math.max(
    Date.parse(snapshot.summary.simulation_at),
    Date.parse(detail.data?.recorded_to ?? snapshot.summary.simulation_at),
  );
  const maxGapMs = (detail.data?.rules.max_gps_gap_s ?? Infinity) * 1000;
  const history = useQuery<LiveRun>({
    structuralSharing: false,
    queryKey: ["run-preview-tracks", id, running],
    enabled: end >= startAt,
    refetchInterval: running ? 5000 : false,
    queryFn: async ({ signal, client, queryKey }) => {
      const prior = client.getQueryData<LiveRun>(queryKey);
      const start = prior ? Math.min(end, Date.parse(prior.at)) : startAt;
      const { data } = await fetchClient.GET("/api/runs/{run_id}/history", {
        params: {
          path: { run_id: id },
          query: {
            from: new Date(start).toISOString(),
            to: new Date(end + 1).toISOString(),
          },
        },
        signal,
      });
      if (!data) throw new Error("История движения недоступна.");
      return readSnapshot(snapshot, data, maxGapMs, prior);
    },
  });
  const run = useMemo(
    () => readSnapshot(snapshot, undefined, maxGapMs, history.data),
    [snapshot, maxGapMs, history.data],
  );
  return (
    <MapLayers>
      <Focusable
        target={focus === "none" ? null : layout}
        initialOnly={focus === "initial"}
      >
        <LiveLayers
          run={run}
          geometry={layout.geometry}
          stops={layout.markers}
          selectedId={null}
          eventId={null}
          stopId={null}
        />
      </Focusable>
      {selectBus && (
        <BusMarkers
          buses={run.buses}
          selectedBus={null}
          selectBus={selectBus}
        />
      )}
    </MapLayers>
  );
}
