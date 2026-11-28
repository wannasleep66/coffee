// @vitest-environment jsdom
import { act, render } from "@testing-library/react";
import type { ReactElement } from "react";
import type { MapMouseEvent } from "react-map-gl/maplibre";
import { expect, it, vi } from "vitest";
import type { RunSchemas } from "../src/shared/api/schema";
import { RunMapPreview } from "../src/features/map/live/run-map-preview";
import { busLayer, stopLayer } from "../src/features/map/live/ui/live-layers";
import {
  MapLayerContext,
  type MapLayerProps,
} from "../src/features/map/model/map-layers";
import type { MapMarkers } from "../src/features/map/live/ui/events/map-markers";
import type { ComponentProps } from "react";

vi.mock("@tanstack/react-query", async (original) => ({
  ...(await original<typeof import("@tanstack/react-query")>()),
  useQuery: () => ({}),
}));
vi.mock("../src/shared/api/instance", () => ({
  rqClient: { useQuery: () => ({}) },
}));

it("highlights a stop on the preview and opens the bus at the same coordinates separately", () => {
  const coordinates = [65, 57];
  const bus = { run_trip_id: "trip", last_point: { coordinates } };
  const snapshot = {
    summary: { run_id: "run", state: "running" },
    buses: [bus],
    open_episodes: [],
  } as RunSchemas["Live"];
  const plan = {
    route_id: "route",
    stops: [{ stop_id: "stop", coordinates }],
    geometry: { type: "LineString", coordinates: [coordinates, coordinates] },
  } as RunSchemas["PlanSnapshot"];
  let layers: MapLayerProps = {};
  const selectBus = vi.fn();
  const view = render(
    <MapLayerContext.Provider
      value={(value) => {
        layers = value ?? {};
      }}
    >
      <RunMapPreview snapshot={snapshot} plans={[plan]} selectBus={selectBus} />
    </MapLayerContext.Provider>,
  );
  const click = (id: string, layerId: string) =>
    act(() =>
      layers.onClick?.({
        features: [{ id, layer: { id: layerId }, properties: {} }],
      } as MapMouseEvent),
    );
  expect(layers.interactiveLayerIds).toEqual(
    expect.arrayContaining([busLayer, stopLayer]),
  );
  click("stop", stopLayer);
  const [, markers] = layers.children as ReactElement<
    ComponentProps<typeof MapMarkers>
  >[];
  expect(markers.props.selectedStop).toBe("stop");
  expect(selectBus).not.toHaveBeenCalled();
  click("trip", busLayer);
  expect(selectBus).toHaveBeenCalledWith(bus);
  view.unmount();
});
