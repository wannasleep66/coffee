import { Source, Layer } from "react-map-gl/maplibre";
import type { FeatureCollection, LineString, MultiLineString } from "geojson";
import { useMapColors } from "../../model/use-map-colors";

const round = { "line-cap": "round", "line-join": "round" } as const;
const widths = {
  plan: 4.9,
  secondary: 2.4,
  track: 4.9,
  deviation: 5.1,
  gap: 3.8,
};
export function LivePath({
  id,
  data,
  tone,
}: {
  id: string;
  data: MultiLineString | FeatureCollection<LineString | MultiLineString>;
  tone: keyof typeof widths;
}) {
  const colors = useMapColors();
  const width = widths[tone];
  // MapLibre dash lengths are multiples of the line width.
  const dash =
    tone === "gap"
      ? [6 / width, 6 / width]
      : tone === "secondary"
        ? [2 / width, 3 / width]
        : undefined;
  return (
    <Source type="geojson" data={data} tolerance={0}>
      {tone !== "gap" && (
        <Layer
          id={id + "-casing"}
          type="line"
          layout={round}
          paint={{
            "line-width": tone === "secondary" ? 5.7 : 8,
            "line-color": colors.casing,
          }}
        />
      )}
      <Layer
        id={id}
        type="line"
        layout={round}
        paint={{
          "line-width": width,
          "line-color": colors[tone],
          ...(dash && { "line-dasharray": dash }),
        }}
      />
    </Source>
  );
}
