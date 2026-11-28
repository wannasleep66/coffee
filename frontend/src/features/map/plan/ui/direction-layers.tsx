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
    paint: { "line-color": colors.plan, "line-width": 5 },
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
        <Focusable target={selection}>
          {selection && (
            <GeoJsonLayer
              id="selected-stop-halo"
              type="circle"
              data={selection.geometry}
              paint={{
                "circle-radius": 16,
                "circle-color": colors.plan,
                "circle-opacity": 0.22,
              }}
            />
          )}
          <GeoJsonLayer
            id={stopLayerId}
            type="circle"
            promoteId="stopId"
            data={plan.markers}
            paint={{
              "circle-radius": 5,
              "circle-color": selection
                ? [
                    "case",
                    ["==", ["id"], selection.id],
                    colors.plan,
                    colors.stop,
                  ]
                : colors.stop,
              "circle-stroke-color": selection
                ? [
                    "case",
                    ["==", ["id"], selection.id],
                    colors.stop,
                    colors.plan,
                  ]
                : colors.plan,
              "circle-stroke-width": 2.5,
            }}
          />
        </Focusable>
      )}
    </>
  );
}
