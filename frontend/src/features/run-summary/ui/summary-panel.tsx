import { Button } from "@mantine/core";
import { Link, useOutletContext } from "react-router-dom";
import type { PropsWithChildren, ReactNode } from "react";
import { eventNames, RunMapPreview, useRunSnapshot } from "@/features/map";
import { RunExport } from "@/features/run-export";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import dot from "./live-dot.svg";
import right from "./right.svg";
import classes from "./summary-panel.module.css";

const states = {
  running: "Эфир",
  completed: "Завершён",
  stopped: "Остановлен",
  failed: "Ошибка",
};

export function SummaryPanel({ children }: PropsWithChildren) {
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  return (
    <section className={classes.SummaryPanel}>
      <header>
        <h1>Сводка</h1>
        {toggle}
      </header>
      {children}
    </section>
  );
}

export function Dashboard({ runId }: { runId: string }) {
  const { query, plans, clock } = useRunSnapshot(runId);
  const snapshot = query.data;
  const summary = snapshot?.summary;
  return (
    <>
      <QueryStatus
        query={query}
        source="Сводка"
        loading="Загружаем сводку…"
        failure="Не удалось загрузить сводку."
      />
      {snapshot && summary && (
        <>
          <RunMapPreview snapshot={snapshot} plans={plans} />
          <span
            className={classes.Status}
            data-live={summary.state === "running" || undefined}
          >
            {summary.state === "running" && (
              <img src={dot} alt="" width="7" height="7" />
            )}
            {states[summary.state]} ·{" "}
            <time
              dateTime={summary.simulation_at}
              title={new Date(summary.simulation_at).toLocaleString("ru-RU", {
                timeZone: plans[0]?.timezone,
                timeZoneName: "short",
              })}
            >
              {clock(summary.simulation_at)}
            </time>
          </span>
          <dl className={classes.Metrics}>
            <div>
              <dt>На линии</dt>
              <dd>
                {summary.buses_on_line} /{" "}
                {new Set(snapshot.buses.map((b) => b.bus_id)).size}
              </dd>
            </div>
            <div>
              <dt>Открытые сходы</dt>
              <dd data-tone="danger">{summary.open_deviations}</dd>
            </div>
            <div>
              <dt>С зачётом</dt>
              <dd data-tone="success">{summary.passed}</dd>
            </div>
            <div>
              <dt>С незачётом</dt>
              <dd data-tone="danger">{summary.failed}</dd>
            </div>
          </dl>
          <section className={classes.Events}>
            <h2>Последние события</h2>
            {summary.recent_events.length === 0 && <p>Пока нет событий.</p>}
            {summary.recent_events.map((e) => (
              <Link
                key={e.run_trip_id + "/" + e.event_id}
                to={routes.eventOnMap(runId, e.run_trip_id, e)}
                className={classes.Event}
                data-kind={e.kind}
              >
                <span>
                  <strong>{eventNames[e.kind]}</strong>
                  <small>
                    Автобус {e.bus_id} · маршрут {e.route_id}
                  </small>
                </span>
                <time dateTime={e.started_at}>
                  {clock(e.started_at, e.run_trip_id)}
                </time>
                <img src={right} alt="" width="14" height="14" />
              </Link>
            ))}
          </section>
          {snapshot.open_episodes.length > 0 && (
            <details>
              <summary>
                Открытые сходы · {snapshot.open_episodes.length}
              </summary>
              {snapshot.open_episodes.map(({ run_trip_id, episode }) => (
                <Link
                  key={run_trip_id + "/" + episode.event_id}
                  className={classes.Event}
                  to={routes.eventOnMap(runId, run_trip_id, episode)}
                >
                  <span>
                    Автобус{" "}
                    {snapshot.buses.find((b) => b.run_trip_id === run_trip_id)
                      ?.bus_id ?? run_trip_id}
                  </span>
                  <time dateTime={episode.started_at}>
                    {clock(episode.started_at, run_trip_id)}
                  </time>
                  <img src={right} alt="" width="14" height="14" />
                </Link>
              ))}
            </details>
          )}
          <details>
            <summary>Действия с прогоном</summary>
            <Button
              component={Link}
              to={routes.liveFor(runId)}
              variant="default"
              my="xs"
              size="xs"
            >
              Карта прогона
            </Button>
            <RunExport key={runId} runId={runId} assignments={snapshot.buses} />
          </details>
        </>
      )}
    </>
  );
}
