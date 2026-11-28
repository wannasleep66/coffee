// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { RunObservation } from "../src/features/map/live/run-observation";
import { readMapLink, routes } from "../src/shared/model/routes";

const { request } = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("../src/shared/api/instance", async () => {
  const { default: createFetchClient } = await import("openapi-fetch");
  return {
    fetchClient: createFetchClient({
      baseUrl: "http://localhost",
      fetch: request,
    }),
  };
});
vi.mock("../src/features/map/live/live-traffic", () => ({
  LiveTraffic: () => null,
}));
afterEach(cleanup);

function open(liveOnly: boolean, status: number, code: string) {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  request.mockImplementation(() =>
    Promise.resolve(Response.json({ code }, { status })),
  );
  render(
    <MantineProvider env="test">
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/observation"]}>
          <Routes>
            <Route
              path="/observation"
              element={
                <RunObservation
                  liveOnly={liveOnly}
                  runId="missing"
                  link={readMapLink(new URLSearchParams())!}
                />
              }
            />
            <Route path={routes.overview} element={<h1>Сводка</h1>} />
            <Route path={routes.archive} element={<h1>Архив</h1>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );
}

it.each([
  [true, "Сводка"],
  [false, "Архив"],
] as const)(
  "recovers the missing observation in its section (liveOnly=%s)",
  async (liveOnly, name) => {
    open(liveOnly, 404, "run_not_found");
    expect(await screen.findByRole("heading", { name })).toBeDefined();
  },
);

it("keeps temporary server failures retryable", async () => {
  open(true, 503, "unavailable");
  expect(
    await screen.findByText("Эфир · Не удалось получить состояние прогона."),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Повторить" })).toBeDefined();
});
