// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import type { PropsWithChildren } from "react";
import { VisitEventMarkers } from "../src/features/map/live/ui/events/visit-event-markers";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { EventList } from "../src/features/map/live/ui/events/event-list";
import type { RunSchemas } from "../src/shared/api/schema";

vi.mock("react-map-gl/maplibre", () => ({
  Marker: ({
    latitude,
    longitude,
    children,
  }: PropsWithChildren<{ latitude: number; longitude: number }>) => (
    <div data-testid="marker" data-position={[longitude, latitude].join(",")}>
      {children}
    </div>
  ),
}));
afterEach(cleanup);

const first: RunSchemas["DetectedEvent"] = {
  run_id: "run",
  run_trip_id: "trip",
  bus_id: "bus",
  trip_id: "t1",
  plan_version: "v1",
  direction_id: "out",
  route_id: "route",
  kind: "early",
  visit_id: "departure",
  event_id: "early-1",
  started_at: "2026-11-28T08:00:00Z",
  ended_at: "2026-11-28T08:00:00Z",
  coordinates: [65, 57],
};
it("opens the specific stop event for the selected trip when a bus visits twice", () => {
  const open = vi.fn();
  render(
    <EventList
      episodes={[]}
      gaps={[]}
      visitEvents={[
        first,
        {
          ...first,
          kind: "missed_stop",
          visit_id: "return",
          event_id: "missed-2",
          started_at: "2026-11-28T09:00:00Z",
        },
        { ...first, kind: "late", run_trip_id: "other-trip" },
      ]}
      selectedId="trip"
      live
      timezone="UTC"
      open={open}
    />,
  );
  const rows = screen.getAllByRole("button");
  expect(rows.map((r) => r.textContent)).toEqual([
    "Пропуск остановкиbus · 09:00:00",
    "Ранний проездbus · 08:00:00",
  ]);
  fireEvent.click(rows[0]);
  expect(open).toHaveBeenCalledWith("trip", { kind: "event", id: "missed-2" });
});

it("groups events at their recorded coordinates and lets the operator choose a specific event", async () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  const select = vi.fn();
  render(
    <MantineProvider env="test">
      <VisitEventMarkers
        events={[
          first,
          { ...first, kind: "late", event_id: "late-2" },
          { ...first, event_id: "unknown", coordinates: null },
        ]}
        timezone="UTC"
        selectedId={null}
        select={select}
      />
    </MantineProvider>,
  );
  expect(screen.getByTestId("marker").dataset.position).toBe("65,57");
  fireEvent.click(
    screen.getByRole("button", { name: "События у остановки · 2" }),
  );
  fireEvent.click(await screen.findByRole("menuitem", { name: /Опоздание/ }));
  expect(select).toHaveBeenCalledWith("trip", "late-2");
});
