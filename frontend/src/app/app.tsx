import { Outlet } from "react-router-dom";
import { UIProvider } from "./providers/ui";

export default function App() {
  return (
    <UIProvider>
      <Outlet />
    </UIProvider>
  );
}
