import {
  QueryClient,
  QueryClientProvider as TanStackQueryClientProvider,
} from "@tanstack/react-query";
import type { PropsWithChildren } from "react";

// Each workspace section keeps its own successful reads for this tab's lifetime.
const clients = new Map<string, QueryClient>();

export function QueryClientProvider({
  section,
  children,
}: PropsWithChildren<{ section: string }>) {
  let client = clients.get(section);
  if (!client) {
    client = new QueryClient({
      defaultOptions: { queries: { retry: 1, gcTime: Infinity } },
    });
    clients.set(section, client);
  }
  return (
    <TanStackQueryClientProvider client={client}>
      {children}
    </TanStackQueryClientProvider>
  );
}
