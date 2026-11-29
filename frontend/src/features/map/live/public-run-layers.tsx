import { useMemo } from "react";
import { Marker } from "react-map-gl/maplibre";
import type { MultiLineString } from "geojson";
import type { RunSchemas } from "@/shared/api/schema";
import { Focusable, GeoJsonLayer } from "@/shared/ui/map";
import { useMapColors } from "../model/use-map-colors";
import { MapLayers } from "../ui/map-layers";
import classes from "./live-traffic.module.css";

export function PublicRunLayers({
  route_lines,
  buses,
}: Pick<RunSchemas["PublicSummarySchema"], "route_lines" | "buses">) {
  const colors = useMapColors();
  const geometry = useMemo<MultiLineString>(
    () => ({
      type: "MultiLineString",
      coordinates: route_lines.map((line) => line.coordinates),
    }),
    [route_lines],
  );
  return (
    <MapLayers>
      <Focusable initialOnly target={{ geometry }}>
        <GeoJsonLayer
          id="public-planned-routes"
          type="line"
          data={geometry}
          paint={{ "line-color": colors.plan, "line-width": 4 }}
          layout={{ "line-join": "round", "line-cap": "round" }}
        />
        {buses.map((bus) => (
          <Marker
            key={bus.bus_id}
            longitude={bus.coordinates[0]}
            latitude={bus.coordinates[1]}
            anchor="bottom"
          >
            <div
              className={classes.BusPin}
              data-tone={bus.connection === "lost" ? "gap" : undefined}
            >
              <span>
                {bus.bus_id}
                {bus.connection === "lost" && " · БЕЗ GPS"}
              </span>
            </div>
          </Marker>
        ))}
      </Focusable>
    </MapLayers>
  );
}
