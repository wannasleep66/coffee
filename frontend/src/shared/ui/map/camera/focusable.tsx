import { useEffect, type PropsWithChildren } from "react";
import type { LineString, MultiLineString, Point } from "geojson";
import { useMap } from "react-map-gl/maplibre";

type FocusTarget = { geometry: Point | LineString | MultiLineString };

export function Focusable({
  target,
  children,
}: PropsWithChildren<{ target: FocusTarget | null }>) {
  const { current: map } = useMap();
  const geometry = target?.geometry;
  useEffect(() => {
    if (!map || !geometry) return;
    if (geometry.type === "Point") {
      const [lng, lat] = geometry.coordinates;
      map.flyTo({ center: [lng, lat], zoom: Math.max(map.getZoom(), 15) });
      return;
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
    const { left = 0, right = 0, top = 0, bottom = 0 } = map.getPadding();
    const padding = Math.min(
      48,
      (canvas.clientWidth - left - right) / 8,
      (canvas.clientHeight - top - bottom) / 8,
    );
    map.fitBounds([southwest, northeast], { padding, maxZoom: 16 });
  }, [map, geometry]);
  return children;
}
