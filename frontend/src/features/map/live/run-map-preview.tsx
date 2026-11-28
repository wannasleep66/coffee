import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchClient, rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { Focusable } from "@/shared/ui/map";
import { MapLayers } from "../ui/map-layers";
import {
  type LiveRun,
  livePollInterval,
  readSnapshot,
} from "./domain/live-run";
import { mapPlans } from "./model/use-live-plans";
import { MapMarkers } from "./ui/events/map-markers";
import { LiveLayers, stopLayer, busLayer } from "./ui/live-layers";
import { routePickLayers } from "./domain/map-features";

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
  const [stopId, selectStop] = useState<string | null>(null);
  const [selectedRoute, setSelectedRoute] = useState<string>();
  function selectRoute(routeId: string) {
    selectStop(null);
    setSelectedRoute(routeId);
  }
  const running = snapshot.summary.state === "running";
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    {
      params: { path: { run_id: id } },
    },
    { refetchInterval: running ? 5000 : false },
  );
  const catalog = rqClient.useQuery(
    "get",
    "/api/routes",
    {},
    { enabled: plans.length > 1 },
  );
  const routeNames = useMemo(
    () => new Map(catalog.data?.map((r) => [r.route_id, r.name])),
    [catalog.data],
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
    refetchInterval: running
      ? livePollInterval(detail.data?.settings?.motion.gps_interval_s)
      : false,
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
    <MapLayers
      interactiveLayerIds={[
        ...routePickLayers,
        stopLayer,
        ...(selectBus ? [busLayer] : []),
      ]}
      onClick={(event) => {
        const hit = event.features?.[0];
        if (hit?.layer.id === stopLayer && typeof hit.id === "string") {
          selectStop(hit.id);
          return;
        }
        if (hit?.layer.id === busLayer) {
          const bus = run.buses.find((item) => item.run_trip_id === hit.id);
          if (bus) selectBus?.(bus);
          return;
        }
        const routeId = hit?.properties.routeId;
        if (typeof routeId === "string") selectRoute(routeId);
      }}
    >
      <Focusable
        target={focus === "none" ? null : layout}
        initialOnly={focus === "initial"}
      >
        <LiveLayers
          run={run}
          routeNames={routeNames}
          activeRoute={
            plans.find((p) => p.route_id === selectedRoute)?.route_id
          }
          selectRoute={selectRoute}
          plans={plans}
          stops={layout.markers}
          selectedId={null}
          eventId={null}
          stopId={stopId}
        />
      </Focusable>
      <MapMarkers
        stops={layout.stops}
        selectedStop={stopId}
        selectStop={selectStop}
        tracks={run.tracks}
        buses={run.buses}
        selectedBus={null}
        selectBus={selectBus}
      />
    </MapLayers>
  );
}
