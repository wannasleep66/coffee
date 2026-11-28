import { Outlet } from "react-router-dom";
import { QueryClientProvider } from "./providers/query";
import { UIProvider } from "./providers/ui";

export default function App() {
  return (
    <UIProvider>
      <QueryClientProvider>
        <Outlet />
      </QueryClientProvider>
    </UIProvider>
  );
}
