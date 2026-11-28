import { Disclosure } from "@/shared/ui/disclosure";
import { Button } from "@mantine/core";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { useState, type PropsWithChildren, type ReactNode } from "react";
import { RunMapPreview, useRunSnapshot } from "@/features/map";
import { RunExport } from "@/features/run-export";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { SummaryEvents } from "./summary-events";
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

export function Dashboard({
  runId,
  overview = false,
}: {
  runId: string;
  overview?: boolean;
}) {
  const { query, plans, clock, plansReady } = useRunSnapshot(runId);
  const [mobileDetails, setMobileDetails] = useState(false);
  const navigate = useNavigate();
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
        <div
          className={classes.Dashboard}
          data-expanded={mobileDetails || undefined}
        >
          <RunMapPreview
            focus={overview ? (plansReady ? "initial" : "none") : "run"}
            snapshot={snapshot}
            plans={plans}
            selectBus={(bus) =>
              void navigate(routes.liveFor(runId, bus.run_trip_id))
            }
          />
          <Disclosure
            controlProps={{
              className: classes.Status,
              title: "Действия с прогоном",
            }}
            label={
              <span
                className={classes.StatusLabel}
                data-live={summary.state === "running" || undefined}
              >
                {states[summary.state]} ·{" "}
                <time dateTime={summary.simulation_at}>
                  {clock(summary.simulation_at)}
                </time>
              </span>
            }
          >
            <div className={classes.Actions}>
              <Button
                component={Link}
                to={routes.liveFor(runId)}
                variant="default"
                size="xs"
              >
                Карта прогона
              </Button>
              <RunExport key={runId} runId={runId} />
              {snapshot.open_episodes.map(({ run_trip_id, episode }) => (
                <Link
                  key={run_trip_id + "/" + episode.event_id}
                  to={routes.eventOnMap(runId, run_trip_id, episode)}
                >
                  Сход · автобус{" "}
                  {
                    snapshot.buses.find(
                      (bus) => bus.run_trip_id === run_trip_id,
                    )?.bus_id
                  }{" "}
                  · {clock(episode.started_at, run_trip_id)}
                </Link>
              ))}
            </div>
          </Disclosure>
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
          <SummaryEvents snapshot={snapshot} clock={clock} />
          <Button
            variant="default"
            className={classes.MobileToggle}
            aria-expanded={mobileDetails}
            onClick={() => setMobileDetails(!mobileDetails)}
          >
            {mobileDetails
              ? "Свернуть подробности"
              : "Все события и показатели"}
          </Button>
        </div>
      )}
    </>
  );
}
