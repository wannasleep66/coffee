import { Button, Skeleton } from "@mantine/core";
import {
  Navigate,
  Link,
  useNavigate,
  useOutletContext,
} from "react-router-dom";
import {
  useEffect,
  useState,
  type PropsWithChildren,
  type ReactNode,
} from "react";
import { LiveMapButton, RunMapPreview, useRunSnapshot } from "@/features/map";
import { RunExport } from "@/features/run-export";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { SummaryEvents } from "./summary-events";
import classes from "./summary-panel.module.css";

export function SummaryPanel({
  children,
  runId,
  title = "Сводка",
}: PropsWithChildren<{ runId?: string; title?: string }>) {
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  useEffect(() => {
    const previousTitle = document.title;
    document.title = title;
    return () => {
      document.title = previousTitle;
    };
  }, [title]);
  return (
    <section className={classes.SummaryPanel}>
      <header>
        <h1 title={runId}>{title}</h1>
        {toggle}
      </header>
      {children}
    </section>
  );
}

export function DashboardSkeleton() {
  return (
    <div className={classes.Dashboard} aria-hidden="true">
      <Skeleton width={75} height={20} />
      <div className={classes.Actions}>
        <Skeleton height={36} />
        <Skeleton height={36} />
      </div>
      <div className={classes.Metrics}>
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} height={62} />
        ))}
      </div>
      <Skeleton height={47} />
    </div>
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
  if (summary && summary.state !== "running")
    return overview ? null : <Navigate replace to={routes.overview} />;
  return (
    <>
      <QueryStatus
        query={query}
        source="Сводка"
        loading="Загружаем сводку…"
        skeleton={<DashboardSkeleton />}
        failure="Не удалось загрузить сводку."
      />
      {snapshot && summary && (
        <div
          className={classes.Dashboard}
          data-expanded={mobileDetails || undefined}
        >
          <RunMapPreview
            key={runId}
            focus={overview ? (plansReady ? "initial" : "none") : "run"}
            snapshot={snapshot}
            plans={plans}
            selectBus={(bus) =>
              void navigate(routes.liveFor(runId, bus.run_trip_id))
            }
          />
          <time dateTime={summary.simulation_at} title="Время симуляции">
            {clock(summary.simulation_at)}
          </time>
          <div className={classes.Actions}>
            <LiveMapButton runId={runId} />
            <RunExport key={runId} runId={runId} />
          </div>
          {snapshot.open_episodes.map(({ run_trip_id, episode }) => (
            <Link
              key={run_trip_id + "/" + episode.event_id}
              to={routes.eventOnMap(runId, run_trip_id, episode)}
            >
              Сход · автобус{" "}
              {
                snapshot.buses.find((bus) => bus.run_trip_id === run_trip_id)
                  ?.bus_id
              }{" "}
              · {clock(episode.started_at, run_trip_id)}
            </Link>
          ))}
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
