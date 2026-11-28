import {
  useContext,
  useEffect,
  useEffectEvent,
  type PropsWithChildren,
} from "react";
import type { LineString, MultiLineString, Point } from "geojson";
import { useMap } from "react-map-gl/maplibre";

import {
  CameraInsets,
  CameraMoved,
  focusOffset,
  noInsets,
} from "./camera-insets";

type FocusTarget = { geometry: Point | LineString | MultiLineString };

export function Focusable({
  target,
  initialOnly = false,
  framePointWithInsets = false,
  pointSelection,
  children,
}: PropsWithChildren<{
  target: FocusTarget | null;
  initialOnly?: boolean;
  framePointWithInsets?: boolean;
  pointSelection?: { id: string | number } | null;
}>) {
  const { current: map } = useMap();
  const insets = useContext(CameraInsets);
  const moved = useContext(CameraMoved);
  const currentInsets = useEffectEvent(() => insets);
  const geometry = target?.geometry;
  const lineGeometry = geometry?.type === "Point" ? undefined : geometry;
  const [lng, lat] = geometry?.type === "Point" ? geometry.coordinates : [];
  useEffect(() => {
    if (!map || (initialOnly && moved.current)) return;
    const insets = currentInsets();
    if (lng !== undefined && lat !== undefined) {
      map.easeTo({
        duration: 200,
        center: [lng, lat],
        padding: noInsets,
        offset: framePointWithInsets ? focusOffset(insets) : [0, 0],
        zoom: Math.max(map.getZoom(), 15),
      });
      return () => {
        if (map.isEasing()) map.stop();
      };
    }

    if (!lineGeometry) return;
    const lines =
      lineGeometry.type === "LineString"
        ? [lineGeometry.coordinates]
        : lineGeometry.coordinates;
    const southwest: [number, number] = [Infinity, Infinity];
    const northeast: [number, number] = [-Infinity, -Infinity];
    for (const line of lines) {
      for (const [lng, lat] of line) {
        southwest[0] = Math.min(southwest[0], lng);
        southwest[1] = Math.min(southwest[1], lat);
        northeast[0] = Math.max(northeast[0], lng);
        northeast[1] = Math.max(northeast[1], lat);
      }
    }
    if (southwest[0] === Infinity) return;
    const canvas = map.getCanvas();
    const { left, right, top, bottom } = insets;
    const margin = Math.min(
      48,
      (canvas.clientWidth - left - right) / 8,
      (canvas.clientHeight - top - bottom) / 8,
    );
    map.fitBounds([southwest, northeast], {
      padding: {
        left: left + margin,
        right: right + margin,
        top: top + margin,
        bottom: bottom + margin,
      },
      maxZoom: 16,
    });
    return () => {
      if (map.isEasing()) map.stop();
    };
  }, [
    map,
    lng,
    lat,
    lineGeometry,
    initialOnly,
    pointSelection,
    framePointWithInsets,
    moved,
  ]);
  return children;
}
