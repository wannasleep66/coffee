import { expect, it } from "vitest";
import { fetchClient } from "../src/shared/api/instance";

it("reads the active run from the API when the browser has cached an HTML page for its URL", async () => {
  const page = { items: [], next_cursor: null };
  const result = await fetchClient.GET("/api/runs", {
    baseUrl: "http://localhost",
    params: { query: { state: "running", limit: 1 } },
    fetch: async (request) =>
      request.cache === "no-store"
        ? Response.json(page)
        : new Response("<!doctype html>", {
            headers: { "Content-Type": "text/html" },
          }),
  });
  expect(result.data).toEqual(page);
});
