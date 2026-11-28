import { useQueries } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Button } from "@mantine/core";
import { useState } from "react";
import { eventNames } from "@/features/map";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import classes from "./summary-panel.module.css";

export function SummaryEvents({
  snapshot,
  clock,
}: {
  snapshot: RunSchemas["Live"];
  clock: (at: string, tripId?: string) => string;
}) {
  const [showAll, setShowAll] = useState(false);
  const runId = snapshot.summary.run_id;
  const catalog = rqClient.useQuery("get", "/api/routes", undefined, {
    staleTime: 60000,
  });
  const routeNames = new Map(
    catalog.data?.map((route) => [route.route_id, route.name]),
  );
  const completed = snapshot.buses
    .filter((b) => b.state === "completed")
    .sort((a, b) =>
      (b.last_point?.observed_at ?? "").localeCompare(
        a.last_point?.observed_at ?? "",
      ),
    )
    .slice(0, 3);
  const reports = useQueries({
    queries: completed.map((b) =>
      rqClient.queryOptions(
        "get",
        "/api/runs/{run_id}/trips/{run_trip_id}/report",
        {
          params: { path: { run_id: runId, run_trip_id: b.run_trip_id } },
        },
        { staleTime: Infinity },
      ),
    ),
  });
  const events = snapshot.summary.recent_events.map((e) => ({
    key: e.run_trip_id + "/" + e.event_id,
    title: eventNames[e.kind],
    at: e.started_at,
    trip: e.run_trip_id,
    detail:
      "Автобус " +
      e.bus_id +
      " · маршрут " +
      (routeNames.get(e.route_id) ?? e.route_id),
    tone:
      e.kind === "deviation" || e.kind === "missed_stop" ? "deviation" : "gps",
    href: routes.eventOnMap(runId, e.run_trip_id, e),
  }));
  for (const { data: report } of reports) {
    if (!report?.actual_end) continue;
    events.push({
      key: report.run_trip_id,
      title: "Рейс завершён",
      at: report.actual_end,
      trip: report.run_trip_id,
      detail:
        "Автобус " +
        report.bus_id +
        (report.decision
          ? report.decision.verdict === "pass"
            ? " · зачёт"
            : " · незачёт"
          : ""),
      tone: "completed",
      href: routes.reportFor(runId, report.run_trip_id),
    });
  }
  events.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  return (
    <section className={classes.Events}>
      <h2>Последние события</h2>
      {!events.length && <p>Пока нет событий.</p>}
      {(showAll ? events : events.slice(0, 3)).map((e) => (
        <Link
          key={e.key}
          className={classes.Event}
          data-tone={e.tone}
          to={e.href}
        >
          <span>
            <strong>{e.title}</strong>
            <small>{e.detail}</small>
          </span>
          <time dateTime={e.at}>{clock(e.at, e.trip)}</time>
        </Link>
      ))}
      {events.length > 3 && (
        <Button
          size="compact-sm"
          variant="subtle"
          className={classes.More}
          onClick={() => setShowAll(!showAll)}
        >
          {showAll ? "Скрыть дополнительные события" : "Ещё события"}
        </Button>
      )}
    </section>
  );
}
