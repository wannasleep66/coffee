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
    paths: [routes.plan, routes.live],
    icon: "m2 6 7-3 6 3 7-3v15l-7 3-6-3-7 3z M9 3v15 M15 6v15",
    links: [
      { label: "План маршрута", path: routes.plan },
      { label: "Эфир", path: routes.live },
    ],
  },
  {
    label: "Прогоны",
    path: routes.archive,
    paths: [routes.archive, routes.runControl, routes.tripReport],
    icon: "M15 4H8a4 4 0 0 0 0 8h8a4 4 0 0 1 0 8H9 M21 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M7 20a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
    links: [
      { label: "Список", path: routes.archive },
      { label: "Управление", path: routes.runControl },
    ],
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
  const expanded = collapsedPath !== pathname;
  const planOpen = pathname === routes.plan && expanded;
  const liveOpen = pathname === routes.live && expanded;
  const reportOpen =
    Boolean(matchPath(routes.tripReport, pathname)) && expanded;
  const draftOpen = pathname === routes.runControl && expanded;
  const archiveOpen = pathname === routes.archive && expanded;
  const archiveDetail =
    archiveOpen && Boolean(new URLSearchParams(search).get("run_id")?.trim());
  const summaryOpen = active.path === routes.overview && expanded;
  const analyticsOpen = pathname === routes.analytics && expanded;
  const sectionHeader =
    !analyticsOpen &&
    !summaryOpen &&
    !archiveOpen &&
    !planOpen &&
    !liveOpen &&
    !reportOpen &&
    !draftOpen;
  const panelToggle = (
    <button
      className={classes.PanelToggle}
      type="button"
      aria-expanded={expanded}
      aria-controls="section-content"
      aria-label={expanded ? "Свернуть панель" : "Развернуть панель"}
      title={expanded ? "Свернуть панель" : "Развернуть панель"}
      onClick={() => setCollapsedPath(expanded ? pathname : null)}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <path d={expanded ? "m7 7 10 10 M17 7 7 17" : "m6 9 6 6 6-6"} />
      </svg>
    </button>
  );
  return (
    <MapWidget
      planning={pathname === routes.plan}
      live={pathname === routes.live}
      expanded={expanded}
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
            to={active === section ? pathname + search : section.path}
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
        data-summary={summaryOpen || undefined}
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
        {sectionHeader && (
          <header className={classes.Header}>
            <h1>{active.label}</h1>
            {panelToggle}
          </header>
        )}
        <div
          id="section-content"
          hidden={!expanded}
          className={classes.Content}
          key={active.path}
        >
          {sectionHeader && active.links && (
            <nav aria-label={active.label} className={classes.Modes}>
              {active.links.map((link) => (
                <Link
                  key={link.path}
                  to={link.path}
                  aria-current={
                    matchPath(link.path, pathname) ? "page" : undefined
                  }
                >
                  {link.label}
                </Link>
              ))}
            </nav>
          )}
          <QueryClientProvider section={active.path}>
            <Outlet
              context={{
                toggle: panelToggle,
                expand: () => setCollapsedPath(null),
              }}
            />
          </QueryClientProvider>
          {sectionHeader && (
            <a className={classes.Docs} href="/docs">
              Документация API
            </a>
          )}
        </div>
      </aside>
    </MapWidget>
  );
}

export function PlanPanel() {
  return (
    <RoutePlan panelToggle={useOutletContext<{ toggle: ReactNode }>().toggle} />
  );
}
