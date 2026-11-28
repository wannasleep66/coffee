import { createBrowserRouter, RouterProvider } from "react-router-dom";
import App from "./app";
import { QueryClientProvider } from "./providers/query";
import { RealtimeProvider } from "./providers/realtime";
import { UIProvider } from "./providers/ui";

const router = createBrowserRouter([
  {
    path: "/",
    element: (
      <UIProvider>
        <QueryClientProvider>
          <RealtimeProvider options={null}>
            <App />
          </RealtimeProvider>
        </QueryClientProvider>
      </UIProvider>
    ),
  },
]);

export function Router() {
  return <RouterProvider router={router} />;
}
