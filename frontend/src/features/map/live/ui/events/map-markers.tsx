import { Marker } from "react-map-gl/maplibre";
import { Tooltip } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";
import type { Bus } from "../../domain/live-run";
import { useMapColors } from "../../../model/use-map-colors";
import { colorKey } from "../../domain/map-features";
import classes from "../../live-traffic.module.css";

export function MapMarkers({
  buses,
  stops,
  selectedStop,
  selectedBus,
  selectBus,
  selectStop,
  episode,
  timezone,
}: {
  buses: Bus[];
  stops: RunSchemas["PlanSnapshot"]["stops"];
  selectedStop: string | null;
  selectedBus: string | null;
  selectBus: (bus: Bus) => void;
  selectStop: (id: string) => void;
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
      <BusMarkers
        buses={buses}
        selectedBus={selectedBus}
        selectBus={selectBus}
      />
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

export function BusMarkers({
  buses,
  selectedBus,
  selectBus,
}: {
  buses: Bus[];
  selectedBus: string | null;
  selectBus: (bus: Bus) => void;
}) {
  const colors = useMapColors();
  return buses.map(
    (bus) =>
      bus.last_point && (
        <Marker
          key={bus.run_trip_id}
          longitude={bus.last_point.coordinates[0]}
          latitude={bus.last_point.coordinates[1]}
          anchor="top"
          offset={[0, -14]}
        >
          <button
            className={classes.BusPin}
            aria-pressed={bus.run_trip_id === selectedBus}
            data-lost={bus.connection === "lost" || undefined}
            aria-label={"Автобус " + bus.bus_id + " на карте"}
            onClick={(e) => {
              e.stopPropagation();
              selectBus(bus);
            }}
          >
            <svg
              aria-hidden="true"
              width="28"
              height="28"
              viewBox="0 0 28 28"
              style={{
                color:
                  bus.connection === "lost"
                    ? colors.gap
                    : buses.length > 1
                      ? colors.buses[
                          colorKey(bus.run_trip_id) % colors.buses.length
                        ]
                      : colors.track,
              }}
            >
              <rect
                x="1"
                y="1"
                width="26"
                height="26"
                rx="8"
                fill="currentColor"
                stroke="white"
                strokeWidth="2"
              />
              <g
                fill="none"
                stroke="white"
                strokeWidth="1.6"
                strokeLinejoin="round"
              >
                <rect x="7.5" y="5" width="13" height="15" rx="3" />
                <path d="M8 14h12M14 6v8M9 20v3m10-3v3M10 17h2m4 0h2" />
              </g>
            </svg>
            <span>
              {bus.bus_id}
              {bus.connection === "lost" && " · БЕЗ GPS"}
            </span>
          </button>
        </Marker>
      ),
  );
}
