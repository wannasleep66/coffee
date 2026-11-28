import { rqClient } from "@/shared/api/instance";

import { livePollInterval } from "../domain/live-run";
import { useLivePlans } from "./use-live-plans";

export function useRunSnapshot(runId: string) {
  const detail = rqClient.useQuery("get", "/api/runs/{run_id}", {
    params: { path: { run_id: runId } },
  });
  const interval = livePollInterval(
    detail.data?.settings?.motion.gps_interval_s,
  );
  const query = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/live",
    { params: { path: { run_id: runId } } },
    {
      refetchInterval: (query) =>
        query.state.data?.summary.state === "running" ? interval : false,
    },
  );
  const buses = query.data?.buses ?? [];
  const { plans, reads } = useLivePlans(runId, buses);
  const clocks = new Map(
    plans.map((plan) => [
      JSON.stringify([plan.direction_id, plan.plan_version]),
      new Intl.DateTimeFormat("ru-RU", {
        timeZone: plan.timezone,
        timeStyle: "medium",
      }),
    ]),
  );
  const defaultClock =
    clocks.values().next().value ??
    new Intl.DateTimeFormat("ru-RU", { timeStyle: "medium" });
  const byTrip = new Map(
    buses.map((bus) => [
      bus.run_trip_id,
      clocks.get(JSON.stringify([bus.direction_id, bus.plan_version])),
    ]),
  );
  function clock(at: string, tripId?: string) {
    return ((tripId && byTrip.get(tripId)) || defaultClock).format(
      Date.parse(at),
    );
  }
  return {
    query,
    plans,
    clock,
    plansReady: reads.every((read) => read.data || read.isError),
  };
}
