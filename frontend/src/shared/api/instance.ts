import createFetchClient from "openapi-fetch";
import createReactQueryClient from "openapi-react-query";
import type { paths } from "./schema";

export const fetchClient = createFetchClient<paths>({
  // TanStack Query owns snapshots. Read fresh API responses on each network request.
  cache: "no-store",
  baseUrl: import.meta.env.VITE_API_URL ?? "",
});

export const rqClient = createReactQueryClient(fetchClient);
