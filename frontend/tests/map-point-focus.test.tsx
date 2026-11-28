// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { Focusable } from "../src/shared/ui/map/camera/focusable";
import { Followable } from "../src/shared/ui/map/camera/followable";
import { CameraInsets } from "../src/shared/ui/map/camera/camera-insets";

const map = vi.hoisted(() => ({
  easeTo: vi.fn(),
  on: vi.fn(),
  off: vi.fn(),
  stop: vi.fn(),
  isEasing: () => true,
  getZoom: () => 16,
}));
vi.mock("react-map-gl/maplibre", () => ({
  useMap: () => ({ current: map }),
}));

it("focuses the latest stop promptly and keeps the camera still on a data refresh", () => {
  const firstClick = { id: "station" };
  function view(lng: number, selection = firstClick) {
    return (
      <CameraInsets.Provider value={{ left: 400, right: 0, top: 0, bottom: 0 }}>
        <Focusable
          pointSelection={selection}
          target={{ geometry: { type: "Point", coordinates: [lng, 57] } }}
        />
      </CameraInsets.Provider>
    );
  }
  const { rerender } = render(view(65.5));
  rerender(view(65.5));
  expect(map.easeTo).toHaveBeenCalledTimes(1);
  rerender(view(65.5, { id: "station" }));
  expect(map.easeTo).toHaveBeenCalledTimes(2);
  rerender(view(65.6, { id: "next-stop" }));
  expect(map.stop).toHaveBeenCalledTimes(2);
  expect(map.easeTo).toHaveBeenCalledTimes(3);
  const options = map.easeTo.mock.lastCall?.[0];
  expect(options).toMatchObject({
    center: [65.6, 57],
    padding: { top: 0, bottom: 0, left: 0, right: 0 },
    zoom: 16,
  });
  expect(options.duration).toBeLessThanOrEqual(250);
});

it("centers a point event with the side panel open", () => {
  render(
    <CameraInsets.Provider value={{ left: 518, right: 0, top: 0, bottom: 185 }}>
      <Focusable
        target={{ geometry: { type: "Point", coordinates: [65.5, 57] } }}
      />
    </CameraInsets.Provider>,
  );
  const options = map.easeTo.mock.lastCall?.[0];
  expect(options.center).toEqual([65.5, 57]);
  expect(options.offset ?? [0, 0]).toEqual([0, 0]);
});

it("centers the bus on acquisition and on each subsequent GPS fix", () => {
  const view = (longitude: number) => (
    <CameraInsets.Provider value={{ left: 518, right: 0, top: 0, bottom: 185 }}>
      <Followable
        coordinates={[longitude, 57]}
        minZoom={15}
        onInterrupt={vi.fn()}
      />
    </CameraInsets.Provider>
  );
  const { rerender } = render(view(65.5));
  for (const longitude of [65.5, 65.6]) {
    rerender(view(longitude));
    const options = map.easeTo.mock.lastCall?.[0];
    expect(options.center).toEqual([longitude, 57]);
    expect(options.offset ?? [0, 0]).toEqual([0, 0]);
    if (longitude === 65.6) expect(options.duration).toBe(0);
  }
});
