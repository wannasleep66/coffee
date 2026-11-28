import { useMemo } from "react";
import type { FeatureCollection, MultiLineString, Point } from "geojson";
import { GeoJsonLayer } from "@/shared/ui/map";
import { trackFeatures, busFeatures } from "../domain/map-features";
import type { LiveRun } from "../domain/live-run";

export const stopLayer = "live-stops";
export const busLayer = "live-buses";
export function LiveLayers({
  run,
  selectedId,
  eventId,
  geometry,
  stops,
  stopId,
}: {
  run: LiveRun;
  selectedId: string | null;
  eventId: string | null;
  geometry: MultiLineString;
  stops: FeatureCollection<Point>;
  stopId: string | null;
}) {
  const { tracks, deviations, uncertain, marks, gaps } = useMemo(
    () => trackFeatures(run.tracks, run.maxGapMs),
    [run.tracks, run.maxGapMs],
  );
  const buses = useMemo(() => busFeatures(run.buses), [run.buses]);
  return (
    <>
      <GeoJsonLayer
        id="live-plans"
        type="line"
        data={geometry}
        paint={{
          "line-width": 7,
          "line-color": "#1864ab",
          "line-opacity": 0.75,
        }}
      />
      <GeoJsonLayer
        id="live-tracks"
        type="line"
        data={tracks}
        layout={{ "line-join": "round", "line-cap": "round" }}
        paint={{ "line-width": 3, "line-color": ["get", "color"] }}
      />
      <GeoJsonLayer
        id="live-deviations"
        type="line"
        data={deviations}
        layout={{ "line-cap": "round", "line-join": "round" }}
        paint={{ "line-color": "#c92a2a", "line-width": 5 }}
      />
      <GeoJsonLayer
        id="live-uncertain-tracks"
        type="line"
        data={uncertain}
        paint={{
          "line-color": "#e8aa00",
          "line-width": 4,
          "line-dasharray": [2, 1.5],
        }}
      />
      <GeoJsonLayer
        id="live-deviation-boundaries"
        type="circle"
        data={marks}
        paint={{
          "circle-radius": [
            "case",
            [
              "all",
              ["==", ["get", "runTripId"], selectedId ?? ""],
              ["==", ["get", "eventId"], eventId ?? ""],
            ],
            14,
            8,
          ],
          "circle-color": [
            "case",
            ["==", ["get", "kind"], "exit"],
            "#c92a2a",
            "#fff",
          ],
          "circle-stroke-color": "#c92a2a",
          "circle-stroke-width": 3,
        }}
      />
      <GeoJsonLayer
        id="live-gps-gaps"
        type="circle"
        data={gaps}
        paint={{
          "circle-radius": 4,
          "circle-color": "#ffd43b",
          "circle-stroke-color": "#805500",
          "circle-stroke-width": 1,
        }}
      />
      <GeoJsonLayer
        id={stopLayer}
        type="circle"
        promoteId="id"
        data={stops}
        paint={{
          "circle-color": [
            "case",
            ["==", ["get", "id"], stopId ?? ""],
            "#228be6",
            "#fff",
          ],
          "circle-radius": ["case", ["==", ["get", "id"], stopId ?? ""], 9, 6],
          "circle-stroke-color": "#1864ab",
          "circle-stroke-width": 2,
        }}
      />
      <GeoJsonLayer
        id={busLayer}
        type="circle"
        data={buses}
        promoteId="id"
        paint={{
          "circle-color": [
            "case",
            ["get", "lost"],
            "#f5ba2c",
            ["get", "color"],
          ],
          "circle-radius": [
            "case",
            ["==", ["get", "id"], selectedId ?? ""],
            11,
            7,
          ],
          "circle-stroke-color": "#fff",
          "circle-stroke-width": 2,
        }}
      />
    </>
  );
}
