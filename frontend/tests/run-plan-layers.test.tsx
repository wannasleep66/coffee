// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, it, vi } from "vitest";
import { RunPlanLayers } from "../src/features/map/live/ui/run-plan-layers";

vi.mock("react-map-gl/maplibre", () => ({
  Marker: ({ children }: { children: ReactNode }) => children,
}));
const { path } = vi.hoisted(() => ({ path: vi.fn(() => null) }));
vi.mock("../src/features/map/live/ui/live-path", () => ({ LivePath: path }));

it("keeps route IDs on the map lines and selects a route by its label", () => {
  const geometry = {
    type: "LineString" as const,
    coordinates: [
      [65.53, 57.15],
      [65.54, 57.16],
    ],
  };
  const plans = ["r7", "r30"].map((route_id) => ({ route_id, geometry }));
  const names = new Map([
    ["r7", "№ 7"],
    ["r30", "№ 30"],
  ]);
  const selectRoute = vi.fn();
  const view = render(
    <RunPlanLayers
      selectRoute={selectRoute}
      plans={plans}
      routeNames={names}
      activeRoute="r7"
    />,
  );
  for (const [tone, routeId] of [
    ["plan", "r7"],
    ["secondary", "r30"],
  ]) {
    expect(path).toHaveBeenCalledWith(
      expect.objectContaining({
        tone,
        data: {
          type: "FeatureCollection",
          features: [{ type: "Feature", geometry, properties: { routeId } }],
        },
      }),
      undefined,
    );
  }
  fireEvent.click(screen.getByRole("button", { name: "Выбрать маршрут № 30" }));
  expect(selectRoute).toHaveBeenCalledWith("r30");
  view.rerender(
    <RunPlanLayers
      selectRoute={selectRoute}
      plans={plans}
      routeNames={names}
      activeRoute="r30"
    />,
  );
  expect(screen.getByText("№ 7")).toBeDefined();
  expect(screen.queryByText("№ 30")).toBeNull();
});
