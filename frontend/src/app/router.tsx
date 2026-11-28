import { SectionPage } from "./section-page";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { RoutePlan } from "@/features/map";
import App from "./app";
import { MapShell } from "./map-shell";

const router = createBrowserRouter([
  {
    element: <App />,
    children: [
      {
        path: routes.plan,
        element: <MapShell />,
        children: [
          { index: true, element: <RoutePlan /> },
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
            element: (
              <SectionPage
                name="Эфир"
                load={() => import("@/features/map/live.page")}
              />
            ),
          },
          {
            path: routes.runControl,
            element: (
              <SectionPage
                name="Управление прогонами"
                load={() => import("@/features/run-control/run-control.page")}
              />
            ),
          },
          {
            path: routes.archive,
            element: (
              <SectionPage
                name="Архив"
                load={() => import("@/features/run-archive/run-archive.page")}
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
                name="Сводка прогона"
                load={() => import("@/features/run-summary/run-summary.page")}
              />
            ),
          },
          {
            path: routes.tripReport,
            element: (
              <SectionPage
                name="Отчёт"
                load={() => import("@/features/trip-report/trip-report.page")}
              />
            ),
          },
        ],
      },
    ],
  },
]);

export function Router() {
  return <RouterProvider router={router} />;
}
