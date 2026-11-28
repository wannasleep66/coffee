// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import type { FeatureCollection, LineString } from "geojson";
import type { ReactElement } from "react";
import type { MapMouseEvent } from "react-map-gl/maplibre";
import { afterEach, expect, it, vi } from "vitest";
import { RoutePlan } from "../src/features/map/plan/ui/route-plan";
import {
  MapLayerContext,
  type MapLayerProps,
} from "../src/features/map/model/map-layers";
import { rqClient } from "../src/shared/api/instance";

afterEach(() => vi.unstubAllGlobals());

it("opens the direction hit on the catalog map", () => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
      unobserve() {}
    },
  );
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  const client = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity } },
  });
  const directions = [
    { direction_id: "out", from_stop_name: "Парк", to_stop_name: "Вокзал" },
    { direction_id: "back", from_stop_name: "Вокзал", to_stop_name: "Парк" },
  ];
  client.setQueryData(rqClient.queryOptions("get", "/api/routes").queryKey, [
    { route_id: "r7", name: "7", directions },
  ]);
  for (const direction of directions) {
    client.setQueryData(
      rqClient.queryOptions("get", "/api/directions/{direction_id}", {
        params: { path: { direction_id: direction.direction_id } },
      }).queryKey,
      {
        ...direction,
        route_id: "r7",
        stops: [],
        visits: [],
        trips: [],
        timezone: "UTC",
        geometry: {
          type: "LineString",
          coordinates: [
            [65, 57],
            [66, 58],
          ],
        },
      },
    );
  }
  let layers: MapLayerProps = {};
  const expand = vi.fn();
  const view = render(
    <MantineProvider>
      <QueryClientProvider client={client}>
        <MapLayerContext.Provider
          value={(props) => {
            layers = props ?? {};
          }}
        >
          <RoutePlan panelToggle={null} expand={expand} />
        </MapLayerContext.Provider>
      </QueryClientProvider>
    </MantineProvider>,
  );
  const layer = layers.children as ReactElement<{
    id: string;
    data: FeatureCollection<LineString>;
  }>;
  expect(layers.interactiveLayerIds).toContain(layer.props.id);
  const hit = layer.props.data.features.find(
    (f) => f.properties?.directionId === "back",
  );
  expect(hit).toBeDefined();
  act(() => layers.onClick?.({ features: [hit] } as MapMouseEvent));
  expect(screen.getByRole("heading", { name: "Маршрут 7" })).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Вокзал → Парк", pressed: true }),
  ).toBeDefined();
  expect(expand).toHaveBeenCalledOnce();
  view.unmount();
  client.clear();
});
