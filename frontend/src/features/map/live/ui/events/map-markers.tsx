import { Marker } from "react-map-gl/maplibre";
import { Tooltip } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";
import type { Bus } from "../../domain/live-run";
import classes from "../../live-traffic.module.css";

export function MapMarkers({
  buses,
  stops,
  selectedStop,
  selectBus,
  selectStop,
  episode,
  timezone,
}: {
  buses: Bus[];
  stops: RunSchemas["PlanSnapshot"]["stops"];
  selectedStop: string | null;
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
      {buses.map(
        (bus) =>
          bus.last_point && (
            <Marker
              key={bus.run_trip_id}
              longitude={bus.last_point.coordinates[0]}
              latitude={bus.last_point.coordinates[1]}
              anchor="top"
              offset={[0, 9]}
            >
              <button
                className={classes.BusPin}
                data-lost={bus.connection === "lost" || undefined}
                aria-label={"Автобус " + bus.bus_id + " на карте"}
                onClick={(e) => {
                  e.stopPropagation();
                  selectBus(bus);
                }}
              >
                {bus.bus_id}
                {bus.connection === "lost" && " · БЕЗ GPS"}
              </button>
            </Marker>
          ),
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
