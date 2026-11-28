import type { RunSchemas } from "@/shared/api/schema";

export function upcomingStops(
  plan: RunSchemas["PlanSnapshot"]["visits"],
  results: RunSchemas["VisitResult"][],
  active: boolean,
  replayAt?: number,
) {
  const ordered = plan.toSorted((a, b) => a.position - b.position);
  if (replayAt !== undefined)
    return ordered
      .filter((visit) => Date.parse(visit.planned_at) >= replayAt)
      .slice(0, 3);
  if (!active) return [];
  const statuses = new Map(
    results.map((visit) => [visit.visit_id, visit.status]),
  );
  // A bypassed stop may stay pending until the detector finalizes the trip.
  const lastConfirmed = ordered.findLastIndex(
    (visit) => statuses.get(visit.visit_id) === "confirmed",
  );
  return ordered
    .slice(lastConfirmed + 1)
    .filter((visit) => statuses.get(visit.visit_id) === "pending")
    .slice(0, 3);
}
