import { Marker } from "react-map-gl/maplibre";
import { Tooltip } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";
import type { Bus, LiveRun } from "../../domain/live-run";

import { busTone } from "../../domain/map-features";
import classes from "../../live-traffic.module.css";

export function MapMarkers({
  buses,
  tracks,
  stops,
  selectedStop,
  selectedBus,
  selectBus,
  selectStop,
  episode,
  eventLocation,
  timezone,
}: {
  buses: Bus[];
  tracks: LiveRun["tracks"];
  stops: RunSchemas["PlanSnapshot"]["stops"];
  selectedStop: string | null;
  selectedBus: string | null;
  selectBus?: (bus: Bus) => void;
  selectStop: (id: string) => void;
  eventLocation?: { longitude: number; latitude: number; label: string };
  episode?: RunSchemas["Episode"];
  timezone?: string;
}) {
  return (
    <>
      {stops.map((stop) => (
        <Marker
          key={stop.stop_id}
          longitude={stop.coordinates[0]}
          latitude={stop.coordinates[1]}
        >
          <Tooltip
            label={stop.name}
            events={{ hover: true, focus: true, touch: false }}
            withinPortal
            position="top"
            middlewares={{ flip: true, shift: true }}
          >
            <button
              className={classes.StopPin}
              aria-label={"Остановка " + stop.name}
              aria-pressed={selectedStop === stop.stop_id}
              onClick={(e) => {
                e.stopPropagation();
                selectStop(stop.stop_id);
              }}
            />
          </Tooltip>
        </Marker>
      ))}
      {selectBus && (
        <BusMarkers
          buses={buses}
          tracks={tracks}
          selectedBus={selectedBus}
          selectBus={selectBus}
        />
      )}
      {eventLocation && (
        <Marker
          longitude={eventLocation.longitude}
          latitude={eventLocation.latitude}
          anchor="bottom"
          style={{ pointerEvents: "none", zIndex: 3 }}
        >
          <div className={classes.EventLocation}>{eventLocation.label}</div>
        </Marker>
      )}
      {episode &&
        (
          [
            [episode.exit_coordinates, episode.started_at, "Выход с трассы"],
            [
              episode.end_reason === "returned"
                ? episode.return_coordinates
                : null,
              episode.ended_at,
              "Возврат на трассу",
            ],
          ] as const
        ).map(
          ([position, at, label], i) =>
            position &&
            at && (
              <Marker
                key={label}
                longitude={position[0]}
                latitude={position[1]}
                anchor={i ? "bottom-left" : "top-right"}
                offset={i ? [8, -8] : [-8, 8]}
                style={{ pointerEvents: "none" }}
              >
                <div className={classes.Boundary}>
                  <b>{label}</b>
                  {new Date(at).toLocaleTimeString("ru-RU", {
                    timeZone: timezone,
                  })}
                </div>
              </Marker>
            ),
        )}
    </>
  );
}

function BusMarkers({
  buses,
  tracks,
  selectedBus,
  selectBus,
}: {
  buses: Bus[];
  tracks: LiveRun["tracks"];
  selectedBus: string | null;
  selectBus: (bus: Bus) => void;
}) {
  return buses.map(
    (bus) =>
      bus.last_point && (
        <Marker
          key={bus.run_trip_id}
          longitude={bus.last_point.coordinates[0]}
          latitude={bus.last_point.coordinates[1]}
          anchor="top"
          style={{
            pointerEvents: "none",
            zIndex: bus.run_trip_id === selectedBus ? 2 : 1,
          }}
        >
          <button
            className={classes.BusPin}
            aria-pressed={bus.run_trip_id === selectedBus}
            data-tone={busTone(bus, tracks.get(bus.run_trip_id))}
            aria-label={"Автобус " + bus.bus_id + " на карте"}
            onClick={(e) => {
              e.stopPropagation();
              selectBus(bus);
            }}
          >
            <span>
              {bus.bus_id}
              {bus.connection === "lost" && " · БЕЗ GPS"}
            </span>
          </button>
        </Marker>
      ),
  );
}
