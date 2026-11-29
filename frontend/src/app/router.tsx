import { SectionPage } from "./section-page";
import {
  createBrowserRouter,
  Navigate,
  replace,
  RouterProvider,
} from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { QueryClientProvider } from "./providers/query";
import { SessionGate } from "@/features/internal-session";
import App from "./app";
import { MapShell, PlanPanel } from "./map-shell";

const router = createBrowserRouter([
  {
    element: <App />,
    children: [
      {
        index: true,
        element: (
          <QueryClientProvider section={routes.public}>
            <SectionPage
              name="Сводка"
              load={() => import("@/features/run-summary/public.page")}
            />
          </QueryClientProvider>
        ),
      },
      ...["plan", "summary", "archive", "analytics", "live", "runs"].map(
        (section) => ({
          path: section + "/*",
          loader: ({ request }: { request: Request }) => {
            const url = new URL(request.url);
            return replace(routes.internal + url.pathname + url.search);
          },
        }),
      ),
      {
        path: routes.internal,
        element: (
          <QueryClientProvider section="session">
            <SessionGate />
          </QueryClientProvider>
        ),
        children: [
          { index: true, element: <Navigate to={routes.plan} replace /> },
          {
            element: <MapShell />,
            children: [
              { path: routes.plan, element: <PlanPanel /> },
              {
                path: routes.overview,
                element: (
                  <SectionPage
                    name="Сводка"
                    load={() => import("@/features/run-summary/overview.page")}
                  />
                ),
              },
              {
                path: routes.live,
                loader: ({ request }) => {
                  const { searchParams } = new URL(request.url);
                  const runId = searchParams.get("run_id")?.trim();
                  if (runId)
                    return replace(routes.observationFor(runId, searchParams));
                  return replace(routes.plan);
                },
              },
              {
                path: routes.runControl,
                element: (
                  <SectionPage
                    name="Управление прогонами"
                    load={() =>
                      import("@/features/run-control/run-control.page")
                    }
                  />
                ),
              },
              {
                path: routes.archive,
                element: (
                  <SectionPage
                    name="Прогоны"
                    load={() =>
                      import("@/features/run-archive/run-archive.page")
                    }
                  />
                ),
              },
              {
                path: routes.recording,
                element: (
                  <SectionPage
                    name="Запись прогона"
                    load={() => import("@/features/run-archive/recording.page")}
                  />
                ),
              },
              {
                path: routes.analytics,
                element: (
                  <SectionPage
                    name="Аналитика"
                    load={() => import("@/features/analytics/analytics.page")}
                  />
                ),
              },
              {
                path: routes.summary,
                element: (
                  <SectionPage
                    name="Сводка"
                    load={() =>
                      import("@/features/run-summary/run-summary.page")
                    }
                  />
                ),
              },
              {
                path: routes.tripReport,
                element: (
                  <SectionPage
                    name="Отчёт"
                    load={() =>
                      import("@/features/trip-report/trip-report.page")
                    }
                  />
                ),
              },
            ],
          },
        ],
      },
    ],
  },
]);

export function Router() {
  return <RouterProvider router={router} />;
}
