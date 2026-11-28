import { useEffect } from "react";
import { useDocumentVisibility, useReducedMotion } from "@mantine/hooks";
import { useMap } from "react-map-gl/maplibre";
import { GeoJsonLayer, type GeoJsonLayerProps } from "./geo-json-layer";

type LineProps = Extract<GeoJsonLayerProps, { type: "line" }>;
type LinePaint = Omit<
  NonNullable<LineProps["paint"]>,
  "line-dasharray" | "line-pattern" | "line-gradient"
>;
export type LinePattern = "dashes" | "dots";

type DirectionalLineProps = Omit<LineProps, "type" | "paint"> &
  (
    | { pattern?: "dashes"; paint?: LinePaint }
    | {
        pattern: "dots";
        paint?: Omit<LinePaint, "line-color"> & { "line-color"?: string };
      }
  );

const cycleMs = 1200;
const dash = 3;
const gap = 2;
// MapLibre caches each distinct dash array. Reuse a finite cycle at any refresh rate.
const frames = Array.from({ length: 80 }, (_, index) => {
  const offset = (index / 80) * (dash + gap);
  if (offset === 0) return [dash, gap];
  if (offset < gap) return [0, offset, dash, gap - offset];
  return [offset - gap, gap, dash - (offset - gap), 0];
});

/** The pattern moves from the first coordinate to the last of each LineString. */
export function DirectionalLineLayer({
  id,
  pattern = "dashes",
  paint,
  ...props
}: DirectionalLineProps) {
  const { current } = useMap();
  const map = current?.getMap();
  const visibility = useDocumentVisibility();
  const reducedMotion = useReducedMotion();
  const moving = !reducedMotion && visibility === "visible";
  const imageId = `directional-dots-${id}`;
  const color = paint?.["line-color"];
  const dotColor = typeof color === "string" ? color : "#000";
  const roundCaps = props.layout?.["line-cap"] === "round";

  useEffect(() => {
    if (!map || pattern !== "dots") return;
    const canvas = document.createElement("canvas");
    canvas.width = 32;
    canvas.height = 8;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return;
    ctx.fillStyle = dotColor;

    const draw = (phase: number) => {
      const x = phase * canvas.width;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      // Repeat on both edges so the dot crosses the texture seam intact.
      for (const center of [x - canvas.width, x, x + canvas.width]) {
        ctx.beginPath();
        ctx.arc(center, 4, 3.5, 0, 2 * Math.PI);
        ctx.fill();
      }
      return ctx.getImageData(0, 0, canvas.width, canvas.height);
    };
    const addImage = () => {
      if (!map.hasImage(imageId)) map.addImage(imageId, draw(0.5));
    };
    let request: number;
    const animate = (now: number) => {
      if (map.hasImage(imageId)) {
        map.updateImage(imageId, draw((now % cycleMs) / cycleMs));
        map.triggerRepaint();
      }
      request = requestAnimationFrame(animate);
    };
    function onMissing(event: { id: string }) {
      if (event.id === imageId) addImage();
    }
    map.on("styleimagemissing", onMissing);
    addImage();
    if (moving) request = requestAnimationFrame(animate);
    return () => {
      cancelAnimationFrame(request);
      map.off("styleimagemissing", onMissing);
      if (map.hasImage(imageId)) map.removeImage(imageId);
    };
  }, [map, pattern, imageId, dotColor, moving]);

  useEffect(() => {
    if (!map || !moving || pattern !== "dashes") return;
    // Rounded dash patterns take 15 atlas rows each. Keep their original 20 phases.
    const stride = roundCaps ? 4 : 1;
    let last = -1;
    let request: number;
    const animate = (now: number) => {
      const frame =
        Math.floor(((now % cycleMs) / cycleMs) * (frames.length / stride)) *
        stride;
      if (frame !== last && map.getLayer(id)) {
        map.setPaintProperty(id, "line-dasharray", frames[frame]);
        last = frame;
      }
      request = requestAnimationFrame(animate);
    };
    request = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(request);
  }, [map, id, pattern, moving, roundCaps]);

  return (
    <GeoJsonLayer
      {...props}
      id={id}
      type="line"
      paint={
        pattern === "dots"
          ? { ...paint, "line-pattern": imageId }
          : { ...paint, "line-dasharray": frames[0] }
      }
    />
  );
}
