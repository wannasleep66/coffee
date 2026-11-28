import type { Point } from "geojson";
import {
  DirectionalLineLayer,
  type LinePattern,
  Focusable,
  GeoJsonLayer,
} from "@/shared/ui/map";
import type { DirectionPlan } from "../domain/direction-plan";
import { stopLayerId } from "../model/use-route-plan";

type DirectionLayersProps = {
  plan: DirectionPlan;
  pattern: LinePattern;
  showStops: boolean;
  selection: { id: string | number; geometry: Point } | null;
};

export function DirectionLayers({
  plan,
  pattern,
  showStops,
  selection,
}: DirectionLayersProps) {
  return (
    <>
      <Focusable target={plan}>
        <DirectionalLineLayer
          id="direction-path"
          data={plan.geometry}
          pattern={pattern}
          layout={{ "line-join": "round" }}
          paint={{
            "line-color": "#1864ab",
            "line-width": 5,
          }}
        />
      </Focusable>
      {showStops && (
        <Focusable target={selection}>
          <GeoJsonLayer
            id={stopLayerId}
            type="circle"
            promoteId="stopId"
            data={plan.markers}
            paint={{
              "circle-radius": selection
                ? ["case", ["==", ["id"], selection.id], 9, 6]
                : 6,
              "circle-color": selection
                ? ["case", ["==", ["id"], selection.id], "#e8590c", "#1864ab"]
                : "#1864ab",
              "circle-stroke-color": "#fff",
              "circle-stroke-width": 2,
            }}
          />
        </Focusable>
      )}
    </>
  );
}
