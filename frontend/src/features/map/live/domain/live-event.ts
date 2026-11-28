import { z } from "zod";

const id = z.string().min(1);
const positiveInteger = z.int().positive();
const timestamp = z
  .string()
  .refine((value) => Number.isFinite(Date.parse(value)));
const coordinates = z.tuple([
  z.number().min(-180).max(180),
  z.number().min(-90).max(90),
]);

const revision = z.object({ run_id: id, revision: positiveInteger });
const trip = revision.extend({ run_trip_id: id });

const gps = trip.extend({
  bus_id: z.string(),
  seq: positiveInteger,
  observed_at: timestamp,
  coordinates,
  speed_mps: z.number().nonnegative(),
  heading_deg: z.number().min(0).lt(360).nullable(),
});

const episode = z.object({
  event_id: id,
  from_visit_id: z.string(),
  to_visit_id: z.string(),
  started_at: timestamp,
  ended_at: timestamp.nullable(),
  exit_coordinates: coordinates,
  return_coordinates: coordinates.nullable(),
  duration_s: z.number().nonnegative().nullable(),
  max_distance_m: z.number().nonnegative(),
  end_reason: z.enum(["returned", "trip_ended"]).nullable(),
});

const visit = z.object({
  visit_id: id,
  stop_id: id,
  planned_at: timestamp,
  observed_at: timestamp.nullable(),
  delta_s: z.number().nullable(),
  status: z.enum(["confirmed", "pending", "unconfirmed", "missed"]),
  schedule_status: z.enum(["early", "late", "on_time"]).nullable(),
});

const runUpdate = revision.extend({
  state: z.enum(["running", "completed", "stopped", "failed"]),
  simulation_at: timestamp,
});
const tripUpdate = trip.extend({
  state: z.enum(["scheduled", "running", "completed", "interrupted", "failed"]),
});

const liveEvent = z.discriminatedUnion("type", [
  z.object({ type: z.literal("gps_point"), payload: gps }),
  z.object({ type: z.literal("run_updated"), payload: runUpdate }),
  z.object({ type: z.literal("trip_updated"), payload: tripUpdate }),
  z.object({
    type: z.literal("episode_updated"),
    payload: trip.extend({ episode }),
  }),
  z.object({
    type: z.literal("visit_updated"),
    payload: trip.extend({ visit }),
  }),
]);

export type LiveEvent = z.infer<typeof liveEvent>;

export function isLiveEvent(data: unknown): data is LiveEvent {
  return liveEvent.safeParse(data).success;
}
