import { RunPlanLayers } from "./run-plan-layers";
import type { RunSchemas } from "@/shared/api/schema";
import { LivePath } from "./live-path";
import { useMemo } from "react";
import type { FeatureCollection, Point } from "geojson";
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
  plans,
  routeNames,
  selectRoute,
  visiblePlans,
  activeRoute,
  stops,
  stopId,
  archivedTrack,
  selectedGap,
}: {
  run: LiveRun;
  selectedId: string | null;
  eventId: string | null;
  plans: RunSchemas["PlanSnapshot"][];
  selectRoute: (id: string) => void;
  routeNames: ReadonlyMap<string, string>;
  visiblePlans?: RunSchemas["PlanSnapshot"][];
  activeRoute?: string;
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
  const buses = useMemo(() => busFeatures(run), [run]);
  return (
    <>
      <RunPlanLayers
        selectRoute={selectRoute}
        routeNames={routeNames}
        plans={plans}
        visiblePlans={visiblePlans}
        activeRoute={activeRoute}
      />
      <LivePath id="live-tracks" data={tracks} tone="track" />
      <LivePath id="live-deviations" data={deviations} tone="deviation" />
      {archived && (
        <LivePath
          id="selected-recorded-deviation"
          data={archived.deviations}
          tone="deviation"
        />
      )}
      <LivePath id="live-uncertain-tracks" data={uncertain} tone="gap" />
      {archived && (
        <>
          <LivePath
            id="selected-recorded-gap"
            data={archived.uncertain}
            tone="gap"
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
            7,
            3.6,
          ],
          "circle-color": [
            "case",
            ["==", ["get", "kind"], "exit"],
            colors.deviation,
            colors.stop,
          ],
          "circle-stroke-color": colors.deviation,
          "circle-stroke-width": 2,
        }}
      />
      <GeoJsonLayer
        id="live-gps-gaps"
        type="circle"
        data={gaps}
        paint={{
          "circle-radius": 4,
          "circle-color": colors.casing,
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
          "circle-color": colors.casing,
          "circle-radius": [
            "case",
            ["==", ["get", "id"], stopId ?? ""],
            9,
            3.5,
          ],
          "circle-stroke-color": [
            "case",
            ["==", ["get", "id"], stopId ?? ""],
            colors.selected,
            colors.plan,
          ],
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
            "match",
            ["get", "tone"],
            "gap",
            colors.gap,
            "deviation",
            colors.deviation,
            colors.track,
          ],
          "circle-radius": [
            "case",
            ["==", ["get", "id"], selectedId ?? ""],
            5.6,
            3.6,
          ],
          "circle-stroke-color": colors.casing,
          "circle-stroke-width": 2.4,
        }}
      />
    </>
  );
}
