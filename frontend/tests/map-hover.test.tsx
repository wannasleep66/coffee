// @vitest-environment jsdom
import { render } from "@testing-library/react";
import type { MapMouseEvent, MapProps } from "react-map-gl/maplibre";
import { expect, it, vi } from "vitest";
import { BaseMap } from "../src/shared/ui/map/base-map";

const { map } = vi.hoisted(() => ({ map: vi.fn((_props: MapProps) => null) }));
vi.mock("react-map-gl/maplibre", () => ({
  default: map,
  NavigationControl: () => null,
}));

it("uses the same nearby stop for the pointer and click when a route overlaps it", () => {
  const onClick = vi.fn();
  render(
    <BaseMap
      mapStyle={{ version: 8, sources: {}, layers: [] }}
      focusInsets={{ left: 0, top: 0, right: 0, bottom: 0 }}
      interactiveLayerIds={["route", "stop"]}
      onClick={onClick}
    />,
  );
  const props = map.mock.lastCall![0];
  const canvas = document.createElement("canvas");
  const stop = { geometry: { type: "Point", coordinates: [65, 57] }, id: "s" };
  const queryRenderedFeatures = vi
    .fn()
    .mockReturnValue([{ geometry: { type: "LineString" } }, stop]);
  const event = {
    point: { x: 20, y: 25 },
    target: {
      getLayer: () => ({}),
      getCanvas: () => canvas,
      queryRenderedFeatures,
      project: () => ({ x: 23, y: 25 }),
    },
  } as unknown as MapMouseEvent;
  props.onMouseMove?.(event);
  expect(canvas.style.cursor).toBe("pointer");
  props.onClick?.(event);
  expect(onClick.mock.calls[0][0].features[0]).toBe(stop);
  const [[left, top], [right, bottom]] = queryRenderedFeatures.mock.calls[0][0];
  expect(left).toBeLessThan(20);
  expect(right).toBeGreaterThan(20);
  expect(top).toBeLessThan(25);
  expect(bottom).toBeGreaterThan(25);
  queryRenderedFeatures.mockReturnValue([]);
  props.onMouseMove?.(event);
  expect(canvas.style.cursor).toBe("");
});
