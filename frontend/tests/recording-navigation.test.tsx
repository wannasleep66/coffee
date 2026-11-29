// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import type { PropsWithChildren } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
import { MapShell } from "../src/app/map-shell";
import { Component as Archive } from "../src/features/run-archive/run-archive.page";
import { Component as Recording } from "../src/features/run-archive/recording.page";
import { Component as Summary } from "../src/features/run-summary/run-summary.page";
import { Component as Overview } from "../src/features/run-summary/overview.page";
import { LiveMapButton } from "../src/features/map/ui/live-map-button";
import { defaultRules } from "../src/features/run-control/domain/settings";
import { routes } from "../src/shared/model/routes";

const at = "2026-11-28T18:00:00Z";
vi.mock("../src/features/map/ui/map-widget", () => ({
  MapWidget: ({ children }: PropsWithChildren) => children,
}));
vi.mock("../src/features/map/live/model/use-live-run", () => ({
  useLiveRun: () => ({
    run: {
      at,
      state: "running",
      buses: [],
      tracks: new Map(),
      maxGapMs: 30000,
    },
  }),
}));
vi.mock("../src/features/map/live/run-map-preview", () => ({
  RunMapPreview: () => null,
}));
vi.mock("../src/shared/api/instance", async (original) => {
  const api = await original<typeof import("../src/shared/api/instance")>();
  return {
    ...api,
    fetchClient: {
      ...api.fetchClient,
      GET: (path: string) => {
        if (path === "/api/session")
          return Promise.resolve({
            response: new Response(null, { status: 204 }),
          });
        throw new Error("Unexpected request: " + path);
      },
    },
    rqClient: {
      ...api.rqClient,
      useQuery: (_method: string, path: string) => {
        if (path === "/api/runs")
          return { data: { items: [{ run_id: "run" }] } };
        if (path === "/api/runs/{run_id}")
          return {
            data: {
              state: "running",
              recorded_from: at,
              route_ids: [],
              assignments: [],
              rules: defaultRules,
              source: "simulation",
            },
          };
        if (path === "/api/runs/{run_id}/live")
          return {
            data: {
              summary: {
                run_id: "run",
                state: "running",
                simulation_at: at,
                recent_events: [],
              },
              buses: [],
              open_episodes: [],
            },
          };
        return { data: undefined };
      },
    },
  };
});
beforeAll(() => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});
afterEach(cleanup);

function open(path: string) {
  render(
    <MantineProvider env="test">
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<MapShell />}>
            <Route path={routes.plan} element={<LiveMapButton runId="run" />} />
            <Route path={routes.overview} element={<Overview />} />
            <Route path={routes.archive} element={<Archive />} />
            <Route path={routes.recording} element={<Recording />} />
            <Route path={routes.summary} element={<Summary />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </MantineProvider>,
  );
}

it("keeps the archive selected when opening the recording of a running run", () => {
  open(routes.archiveFor("run"));
  fireEvent.click(
    screen.getByRole("link", { name: "Открыть запись с начала" }),
  );
  expect(
    screen.getByRole("link", { name: "Прогоны", current: "page" }),
  ).toBeDefined();
  expect(screen.getByRole("region", { name: "Таймлайн" })).toBeDefined();
  expect(screen.getByText("Время записи")).toBeDefined();
  fireEvent.click(screen.getByRole("link", { name: "К карточке прогона" }));
  expect(
    screen.getByRole("link", { name: "Открыть запись с начала" }),
  ).toBeDefined();
});

it("opens observation from the map and returns to metrics through Summary", () => {
  open(routes.plan);
  fireEvent.click(screen.getByRole("link", { name: "Наблюдать" }));
  expect(screen.getByRole("heading", { name: "Наблюдение" })).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Сводка", current: "page" }),
  ).toBeDefined();
  expect(screen.getByRole("link", { name: "К показателям" })).toBeDefined();
  expect(screen.queryByRole("navigation", { name: "Режим карты" })).toBeNull();
  expect(screen.queryByRole("region", { name: "Таймлайн" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Завершить" })).toBeNull();
  expect(screen.queryByLabelText("Состояние прогона")).toBeNull();
  fireEvent.click(
    screen.getByRole("link", { name: "Сводка", current: "page" }),
  );
  expect(screen.getByText("На линии")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Последние события" }),
  ).toBeDefined();
  fireEvent.click(
    within(screen.getByRole("complementary")).getByRole("link", {
      name: "Наблюдать",
    }),
  );
  expect(screen.getByRole("link", { name: "К показателям" })).toBeDefined();
});

it("redirects a saved summary replay link to the archive player", () => {
  open(routes.summaryFor("run") + "?view=map&mode=replay");
  expect(
    screen.getByRole("link", { name: "Прогоны", current: "page" }),
  ).toBeDefined();
  expect(screen.getByText("Время записи")).toBeDefined();
});

it("loads the live map after the overview even though the routes share a display name", async () => {
  window.history.replaceState(null, "", routes.overview);
  const { Router } = await import("../src/app/router");
  render(<Router />);
  const panel = within(await screen.findByRole("complementary"));
  await panel.findByText("На линии");
  fireEvent.click(panel.getByRole("link", { name: "Наблюдать" }));
  await panel.findByRole("searchbox", { name: "Поиск на карте" });
  expect(panel.queryByText("На линии")).toBeNull();
  fireEvent.click(panel.getByRole("link", { name: "К показателям" }));
  await panel.findByText("На линии");
  expect(panel.queryByRole("searchbox", { name: "Поиск на карте" })).toBeNull();
});
