import createFetchClient from "openapi-fetch";
import createReactQueryClient from "openapi-react-query";
import type { paths } from "./schema";

export const fetchClient = createFetchClient<paths>({
  baseUrl: import.meta.env.VITE_API_URL ?? "",
});

export const rqClient = createReactQueryClient(fetchClient);
