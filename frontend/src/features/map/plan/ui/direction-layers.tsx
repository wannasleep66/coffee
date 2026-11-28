import type { Point } from "geojson";
import {
  DirectionalLineLayer,
  type LinePattern,
  Focusable,
  GeoJsonLayer,
} from "@/shared/ui/map";
import { useMapColors } from "../../model/use-map-colors";
import type { DirectionPlan } from "../domain/direction-plan";
import { stopLayerId } from "../model/use-route-plan";

type DirectionLayersProps = {
  plan: DirectionPlan;
  pattern: LinePattern | "solid";
  showStops: boolean;
  selection: { id: string | number; geometry: Point } | null;
};

export function DirectionLayers({
  plan,
  pattern,
  showStops,
  selection,
}: DirectionLayersProps) {
  const colors = useMapColors();
  const path = {
    id: "direction-path",
    data: plan.geometry,
    layout: { "line-join": "round", "line-cap": "round" } as const,
    paint: { "line-color": colors.timetable, "line-width": 5.2 },
  };
  return (
    <>
      <Focusable target={plan}>
        {pattern === "solid" ? (
          <GeoJsonLayer {...path} type="line" />
        ) : (
          <DirectionalLineLayer {...path} pattern={pattern} />
        )}
      </Focusable>
      {showStops && (
        <Focusable target={selection} pointSelection={selection}>
          <GeoJsonLayer
            id={stopLayerId}
            type="circle"
            promoteId="stopId"
            data={plan.markers}
            paint={{
              "circle-radius": selection
                ? ["case", ["==", ["id"], selection.id], 8, 4.5]
                : 4.5,
              "circle-color": colors.stop,
              "circle-stroke-color": selection
                ? [
                    "case",
                    ["==", ["id"], selection.id],
                    colors.selected,
                    colors.stopRing,
                  ]
                : colors.stopRing,
              "circle-stroke-width": 2,
            }}
          />
        </Focusable>
      )}
    </>
  );
}
