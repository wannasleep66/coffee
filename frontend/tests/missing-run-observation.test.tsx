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

function mount(liveOnly: boolean) {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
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

it("refreshes the live map using the configured fractional GPS interval", async () => {
  let snapshots = 0;
  request.mockImplementation((req: Request) => {
    if (new URL(req.url).pathname.endsWith("/live")) {
      snapshots++;
      return Response.json({
        revision: snapshots,
        buses: [],
        open_episodes: [],
        summary: { state: "running", simulation_at: "2026-11-28T18:00:00Z" },
      });
    }
    return Response.json({
      recorded_from: null,
      recorded_to: null,
      rules: { max_gps_gap_s: 30 },
      settings: { motion: { gps_interval_s: 0.25 } },
    });
  });
  mount(true);
  await vi.waitFor(() => expect(snapshots).toBeGreaterThanOrEqual(3), {
    timeout: 1600,
  });
});

it.each([
  [true, "Сводка"],
  [false, "Архив"],
] as const)(
  "recovers the missing observation in its section (liveOnly=%s)",
  async (liveOnly, name) => {
    request.mockImplementation(() =>
      Response.json({ code: "run_not_found" }, { status: 404 }),
    );
    mount(liveOnly);
    expect(await screen.findByRole("heading", { name })).toBeDefined();
  },
);

it("keeps temporary server failures retryable", async () => {
  request.mockImplementation(() =>
    Response.json({ code: "unavailable" }, { status: 503 }),
  );
  mount(true);
  expect(
    await screen.findByText("Эфир · Не удалось получить состояние прогона."),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Повторить" })).toBeDefined();
});
