// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { MapProps } from "react-map-gl/maplibre";
import { afterEach, expect, it, vi } from "vitest";
import { MapShell } from "../src/app/map-shell";
import { SummaryPanel } from "../src/features/run-summary/ui/summary-panel";

vi.mock("react-map-gl/maplibre", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-map-gl/maplibre")>()),
  default: ({ padding, children }: MapProps & { children: ReactNode }) => (
    <div data-testid="map" data-padding={JSON.stringify(padding)}>
      {children}
    </div>
  ),
  NavigationControl: () => null,
}));

afterEach(() => vi.unstubAllGlobals());

it("expands the summary like other panels and preserves the camera on navigation", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={["/summary"]}>
        <Routes>
          <Route path="/" element={<MapShell />}>
            <Route index element={<h1>План маршрутов</h1>} />
            <Route path="summary" element={<SummaryPanel />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </MantineProvider>,
  );
  const map = screen.getByTestId("map");
  const padding = map.dataset.padding;
  fireEvent.click(screen.getByRole("button", { name: "Свернуть панель" }));
  fireEvent.click(screen.getByRole("button", { name: "Развернуть панель" }));
  fireEvent.click(screen.getByRole("button", { name: "Свернуть панель" }));
  fireEvent.click(screen.getByRole("link", { name: "Карта" }));
  expect(screen.getByRole("heading", { name: "План маршрутов" })).toBeDefined();
  expect(screen.getByTestId("map")).toBe(map);
  expect(map.dataset.padding).toBe(padding);
  fireEvent.click(screen.getByRole("link", { name: "Сводка" }));
  expect(screen.getByRole("button", { name: "Свернуть панель" })).toBeDefined();
});
