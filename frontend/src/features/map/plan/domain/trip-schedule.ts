import type { MethodResponse } from "openapi-fetch";
import type { fetchClient } from "@/shared/api/instance";

type Trip = MethodResponse<
  typeof fetchClient,
  "get",
  "/api/directions/{direction_id}"
>["trips"][number];
type Schedule = MethodResponse<
  typeof fetchClient,
  "get",
  "/api/trips/{trip_id}/plan"
>["schedule"];

function localTime(timeZone: string) {
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}

export function readDepartures(trips: Trip[], timezone: string) {
  const time = localTime(timezone);
  const counts = new Map<string, number>();
  // M1 orders these by departure instant and then by trip ID.
  const departures = trips.map((trip) => {
    const label = time.format(new Date(trip.departure_at));
    counts.set(label, (counts.get(label) ?? 0) + 1);
    return { id: trip.trip_id, departure: trip.departure_at, label };
  });
  return departures.map((trip) => ({
    ...trip,
    label:
      counts.get(trip.label) === 1 ? trip.label : trip.label + " · " + trip.id,
  }));
}

export function readSchedule(
  schedule: Schedule,
  departure: string,
  timezone: string,
) {
  const date = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    dateStyle: "short",
  });
  const departureDay = date.format(new Date(departure));
  const time = localTime(timezone);
  return new Map(
    schedule.map((entry) => {
      const instant = new Date(entry.planned_at);
      const parts = [
        time.format(instant),
        entry.event === "departure" ? "отправление" : "прибытие",
      ];
      if (date.format(instant) !== departureDay) parts.push("следующий день");
      if (entry.source === "estimated") parts.push("расчётное время");
      return [entry.visit_id, parts.join(" · ")] as const;
    }),
  );
}
