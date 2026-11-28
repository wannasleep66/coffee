import { type ReactNode, useState } from "react";
import {
  Link,
  matchPath,
  Outlet,
  useLocation,
  useOutletContext,
} from "react-router-dom";
import { MapWidget, RoutePlan } from "@/features/map";
import { routes } from "@/shared/model/routes";
import { QueryClientProvider } from "./providers/query";
import { useOnline } from "@/shared/model/use-online";
import { offlineIcon } from "@/shared/ui/query-status";
import classes from "./map-shell.module.css";

const sections = [
  {
    label: "Сводка",
    path: routes.overview,
    paths: [routes.overview, routes.summary],
    icon: "M3 3h8v11H3z M15 3h6v5h-6z M3 18h8v3H3z M15 12h6v9h-6z",
  },
  {
    label: "Карта",
    path: routes.plan,
    paths: [routes.plan],
    icon: "m2 6 7-3 6 3 7-3v15l-7 3-6-3-7 3z M9 3v15 M15 6v15",
  },
  {
    label: "Прогоны",
    path: routes.archive,
    paths: [
      routes.archive,
      routes.recording,
      routes.runControl,
      routes.tripReport,
    ],
    icon: "M15 4H8a4 4 0 0 0 0 8h8a4 4 0 0 1 0 8H9 M21 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M7 20a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  },
  {
    label: "Аналитика",
    path: routes.analytics,
    paths: [routes.analytics],
    icon: "M1 13h5l3 8 5-18 3 10h6",
  },
];

export function MapShell() {
  const online = useOnline();
  const { pathname, search } = useLocation();
  const active = sections.find((section) =>
    section.paths.some((path) => matchPath(path, pathname)),
  )!;
  const [collapsedPath, setCollapsedPath] = useState<string | null>(null);
  const planOpen = pathname === routes.plan;
  const observingRun =
    Boolean(matchPath(routes.summary, pathname)) &&
    new URLSearchParams(search).get("view") === "map";
  const liveOpen =
    observingRun || Boolean(matchPath(routes.recording, pathname));
  const reportOpen = Boolean(matchPath(routes.tripReport, pathname));
  const draftOpen = pathname === routes.runControl;
  const archiveOpen = pathname === routes.archive;
  const archiveDetail =
    archiveOpen && Boolean(new URLSearchParams(search).get("run_id")?.trim());
  const summaryOpen = active.path === routes.overview;
  const expanded = collapsedPath !== pathname;
  const analyticsOpen = pathname === routes.analytics;
  const toggleLabel = expanded ? "Свернуть панель" : "Развернуть панель";
  const panelToggle = (
    <button
      className={classes.PanelToggle}
      type="button"
      aria-expanded={expanded}
      aria-controls="section-content"
      aria-label={toggleLabel}
      title={toggleLabel}
      onClick={() => setCollapsedPath(expanded ? pathname : null)}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <path d={expanded ? "m6 15 6-6 6 6" : "m6 9 6 6 6-6"} />
      </svg>
    </button>
  );
  return (
    <MapWidget
      planning={pathname === routes.plan}
      live={liveOpen}
      archiveDetail={archiveDetail}
    >
      <nav aria-label="Рабочие разделы" className={classes.Navigation}>
        <span className={classes.Brand} role="img" aria-label="coffee">
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <rect x="2" y="5" width="20" height="13" rx="3" />
            <path d="M3 11h18 M8 6v5 M15 6v5 M5 15h2 M17 15h2 M5 18v2h3v-2 M16 18v2h3v-2" />
          </svg>
        </span>
        {sections.map((section) => (
          <Link
            key={section.path}
            to={
              active === section && !observingRun
                ? pathname + search
                : section.path
            }
            aria-current={active === section ? "page" : undefined}
            onClick={() => setCollapsedPath(null)}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d={section.icon} />
            </svg>
            {section.label}
          </Link>
        ))}
      </nav>
      <aside
        className={classes.Panel}
        data-summary={(summaryOpen && !observingRun) || undefined}
        data-archive={
          archiveOpen ? (archiveDetail ? "detail" : "list") : undefined
        }
        data-plan={planOpen || undefined}
        data-live={liveOpen || undefined}
        data-report={reportOpen || undefined}
        data-analytics={analyticsOpen || undefined}
        data-draft={draftOpen || undefined}
        aria-label={active.label}
      >
        {!online && (
          <div role="status" className={classes.Offline}>
            <img src={offlineIcon} alt="" />
            <div>
              <strong>Нет интернета</strong>
              <small>Автообновление при подключении</small>
            </div>
          </div>
        )}
        <div
          id="section-content"
          data-collapsed={!expanded || undefined}
          className={classes.Content}
          key={active.path}
        >
          <QueryClientProvider section={active.path}>
            <Outlet
              context={{
                toggle: panelToggle,
                expand: () => setCollapsedPath(null),
              }}
            />
          </QueryClientProvider>
        </div>
      </aside>
    </MapWidget>
  );
}

export function PlanPanel() {
  const { toggle, expand } = useOutletContext<{
    toggle: ReactNode;
    expand: () => void;
  }>();
  return <RoutePlan panelToggle={toggle} expand={expand} />;
}
