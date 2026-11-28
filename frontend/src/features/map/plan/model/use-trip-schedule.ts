import { useEffect, useMemo, useState } from "react";
import { rqClient } from "@/shared/api/instance";
import type { DirectionPlan } from "../domain/direction-plan";
import { readSchedule } from "../domain/trip-schedule";

export function useTripSchedule(
  plan: DirectionPlan,
  refreshDirection: () => Promise<unknown>,
) {
  const [choice, selectTrip] = useState<string | null>(null);
  const trip =
    plan.trips.length === 1
      ? plan.trips[0]
      : plan.trips.find((item) => item.id === choice);
  const { data, error, isError, isPending, refetch } = rqClient.useQuery(
    "get",
    "/api/trips/{trip_id}/plan",
    {
      params: { path: { trip_id: trip?.id ?? "" } },
    },
    { enabled: Boolean(trip) },
  );
  const missing = error && "code" in error && error.code === "trip_not_found";
  const mismatch =
    !!data &&
    (data.plan_version !== plan.version ||
      data.direction_id !== plan.id ||
      data.trip_id !== trip?.id);
  useEffect(() => {
    if (missing || mismatch) void refreshDirection();
    if (mismatch) void refetch();
  }, [missing, mismatch, refreshDirection, refetch, trip?.id, plan.version]);

  const times = useMemo(() => {
    if (trip && data && !mismatch && !isError)
      return readSchedule(data.schedule, trip.departure, plan.timezone);
  }, [trip, data, mismatch, isError, plan.timezone]);

  function refresh() {
    if (missing) selectTrip(null);
    void refreshDirection();
    void refetch();
  }
  return {
    trip,
    selectTrip,
    times,
    loading: !!trip && isPending,
    missing,
    mismatch,
    isError,
    refresh,
  };
}
