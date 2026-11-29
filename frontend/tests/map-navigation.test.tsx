// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { MapProps } from "react-map-gl/maplibre";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MapShell, PlanPanel } from "../src/app/map-shell";
import { SummaryPanel } from "../src/features/run-summary/ui/summary-panel";

vi.mock("react-map-gl/maplibre", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-map-gl/maplibre")>()),
  default: ({ padding, children }: MapProps & { children: ReactNode }) => (
    <div data-testid="map" data-padding={JSON.stringify(padding)}>
      {children}
    </div>
  ),
  NavigationControl: () => null,
  Source: ({ children }: { children: ReactNode }) => children,
  Layer: ({ id }: { id: string }) => <span data-testid={id} />,
}));

beforeEach(() => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("expands the summary like other panels and preserves the camera on navigation", () => {
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={["/internal/summary"]}>
        <Routes>
          <Route path="/internal" element={<MapShell />}>
            <Route path="plan" element={<PlanPanel />} />
            <Route path="summary" element={<SummaryPanel />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </MantineProvider>,
  );
  const map = screen.getByTestId("map");
  expect(map.contains(screen.getByTestId("traffic-signals"))).toBe(true);
  const padding = map.dataset.padding;
  fireEvent.click(screen.getByRole("button", { name: "Свернуть панель" }));
  fireEvent.click(screen.getByRole("button", { name: "Развернуть панель" }));
  fireEvent.click(screen.getByRole("button", { name: "Свернуть панель" }));
  fireEvent.click(screen.getByRole("link", { name: "Карта" }));
  expect(screen.getByRole("heading", { name: "План маршрутов" })).toBeDefined();
  expect(screen.queryByText("Активные прогоны")).toBeNull();
  expect(screen.getByTestId("map")).toBe(map);
  expect(map.dataset.padding).toBe(padding);
  fireEvent.click(screen.getByRole("link", { name: "Сводка" }));
  expect(screen.getByRole("button", { name: "Свернуть панель" })).toBeDefined();
});

it("requires login when following a saved general map link", async () => {
  const { fetchClient } = await import("../src/shared/api/instance");
  vi.spyOn(fetchClient, "GET").mockResolvedValue({
    error: {},
    response: new Response(null, { status: 401 }),
  });
  window.history.replaceState(null, "", "/live");
  const { Router } = await import("../src/app/router");
  render(<Router />);
  expect(
    await screen.findByRole("heading", { name: "Вход в кабинет" }),
  ).toBeDefined();
  expect(window.location.pathname).toBe("/internal/plan");
  expect(
    screen.queryByRole("navigation", { name: "Рабочие разделы" }),
  ).toBeNull();
  expect(await screen.findByRole("button", { name: "Войти" })).toBeDefined();
  vi.restoreAllMocks();
});
