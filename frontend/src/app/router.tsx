import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { RoutePlan } from "@/features/map";
import { routes } from "@/shared/model/routes";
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
            lazy: () => import("@/features/run-summary/overview.page"),
          },
          { path: routes.live, lazy: () => import("@/features/map/live.page") },
          {
            path: routes.runControl,
            lazy: () => import("@/features/run-control/run-control.page"),
          },
          {
            path: routes.archive,
            lazy: () => import("@/features/run-archive/run-archive.page"),
          },
          {
            path: routes.analytics,
            lazy: () => import("@/features/analytics/analytics.page"),
          },
          {
            path: routes.summary,
            lazy: () => import("@/features/run-summary/run-summary.page"),
          },
          {
            path: routes.tripReport,
            lazy: () => import("@/features/trip-report/trip-report.page"),
          },
        ],
      },
    ],
  },
]);

export function Router() {
  return <RouterProvider router={router} />;
}
