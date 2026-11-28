import type { ExpressionSpecification } from "maplibre-gl";
import { useMemo } from "react";
import type { FeatureCollection, MultiLineString, Point } from "geojson";
import { useMapColors } from "../../model/use-map-colors";
import { GeoJsonLayer } from "@/shared/ui/map";
import { trackFeatures, busFeatures } from "../domain/map-features";
import type { LiveRun, Track } from "../domain/live-run";

import type { Interval } from "../domain/signal-gaps";

export const stopLayer = "live-stops";
export const busLayer = "live-buses";
export function LiveLayers({
  run,
  selectedId,
  eventId,
  geometry,
  otherRoutes,
  stops,
  stopId,
  archivedTrack,
  selectedGap,
}: {
  run: LiveRun;
  selectedId: string | null;
  eventId: string | null;
  geometry: MultiLineString;
  otherRoutes?: MultiLineString;
  stops: FeatureCollection<Point>;
  stopId: string | null;
  archivedTrack?: Track;
  selectedGap?: Interval;
}) {
  const colors = useMapColors();
  const { tracks, deviations, uncertain, marks, gaps } = useMemo(
    () => trackFeatures(run.tracks, run.maxGapMs),
    [run.tracks, run.maxGapMs],
  );
  const trackColor: string | ExpressionSpecification =
    run.buses.length > 1
      ? [
          "to-color",
          [
            "at",
            ["%", ["get", "colorKey"], colors.buses.length],
            ["literal", colors.buses],
          ],
        ]
      : colors.track;
  const archived = useMemo(() => {
    if (!archivedTrack || !selectedId) return null;
    const full = trackFeatures(
      new Map([[selectedId, archivedTrack]]),
      run.maxGapMs,
    );
    return {
      deviations: {
        ...full.deviations,
        features: full.deviations.features.filter(
          (f) => f.properties?.eventId === eventId,
        ),
      },
      boundaries: {
        ...full.marks,
        features: full.marks.features.filter(
          (f) => f.properties?.eventId === eventId,
        ),
      },
      uncertain: {
        ...full.uncertain,
        features: full.uncertain.features.filter(
          (f) =>
            selectedGap &&
            f.properties &&
            f.properties.from <= selectedGap.to &&
            f.properties.to >= selectedGap.from,
        ),
      },
    };
  }, [archivedTrack, eventId, selectedId, run.maxGapMs, selectedGap]);
  const buses = useMemo(() => busFeatures(run.buses), [run.buses]);
  return (
    <>
      {otherRoutes && (
        <GeoJsonLayer
          id="live-other-routes"
          type="line"
          data={otherRoutes}
          paint={{
            "line-width": 4,
            "line-color": colors.plan,
            "line-opacity": 0.24,
          }}
        />
      )}
      <GeoJsonLayer
        id="live-plans"
        type="line"
        data={geometry}
        paint={{
          "line-width": 7,
          "line-color": colors.plan,
          "line-opacity": 0.75,
        }}
      />
      <GeoJsonLayer
        id="live-tracks"
        type="line"
        data={tracks}
        layout={{ "line-join": "round", "line-cap": "round" }}
        paint={{ "line-width": 3, "line-color": trackColor }}
      />
      <GeoJsonLayer
        id="live-deviations"
        type="line"
        data={deviations}
        layout={{ "line-cap": "round", "line-join": "round" }}
        paint={{ "line-color": colors.deviation, "line-width": 5 }}
      />
      {archived && (
        <GeoJsonLayer
          id="selected-recorded-deviation"
          type="line"
          data={archived.deviations}
          paint={{ "line-color": colors.deviation, "line-width": 5 }}
        />
      )}
      <GeoJsonLayer
        id="live-uncertain-tracks"
        type="line"
        data={uncertain}
        paint={{
          "line-color": colors.gap,
          "line-width": 4,
          "line-dasharray": [2, 1.5],
        }}
      />
      {archived && (
        <>
          <GeoJsonLayer
            id="selected-recorded-gap"
            type="line"
            data={archived.uncertain}
            paint={{
              "line-color": colors.gap,
              "line-width": 4,
              "line-dasharray": [2, 1.5],
            }}
          />
          <GeoJsonLayer
            id="selected-recorded-boundaries"
            type="circle"
            data={archived.boundaries}
            paint={{
              "circle-color": colors.deviation,
              "circle-radius": 6,
              "circle-stroke-color": colors.stop,
              "circle-stroke-width": 4,
            }}
          />
        </>
      )}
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
            colors.deviation,
            colors.stop,
          ],
          "circle-stroke-color": colors.deviation,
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
          "circle-stroke-color": colors.gap,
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
            colors.plan,
            colors.stop,
          ],
          "circle-radius": ["case", ["==", ["get", "id"], stopId ?? ""], 9, 6],
          "circle-stroke-color": colors.plan,
          "circle-stroke-width": 2,
        }}
      />
      <GeoJsonLayer
        id={busLayer}
        type="circle"
        data={buses}
        promoteId="id"
        paint={{
          "circle-color": ["case", ["get", "lost"], colors.gap, trackColor],
          "circle-radius": [
            "case",
            ["==", ["get", "id"], selectedId ?? ""],
            11,
            7,
          ],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        }}
      />
    </>
  );
}
