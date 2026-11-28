import {
  useContext,
  useEffect,
  useEffectEvent,
  type PropsWithChildren,
} from "react";
import type { LineString, MultiLineString, Point } from "geojson";
import { useMap } from "react-map-gl/maplibre";

import { CameraInsets, CameraMoved, focusOffset } from "./camera-insets";

type FocusTarget = { geometry: Point | LineString | MultiLineString };

export function Focusable({
  target,
  initialOnly = false,
  children,
}: PropsWithChildren<{ target: FocusTarget | null; initialOnly?: boolean }>) {
  const { current: map } = useMap();
  const insets = useContext(CameraInsets);
  const moved = useContext(CameraMoved);
  const currentInsets = useEffectEvent(() => insets);
  const geometry = target?.geometry;
  useEffect(() => {
    if (!map || !geometry || (initialOnly && moved.current)) return;
    const insets = currentInsets();
    if (geometry.type === "Point") {
      const [lng, lat] = geometry.coordinates;
      map.flyTo({
        center: [lng, lat],
        offset: focusOffset(insets),
        zoom: Math.max(map.getZoom(), 15),
      });
      return () => {
        if (map.isEasing()) map.stop();
      };
    }

    const lines =
      geometry.type === "LineString"
        ? [geometry.coordinates]
        : geometry.coordinates;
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
  }, [map, geometry, initialOnly, moved]);
  return children;
}
