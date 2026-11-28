import type {
  Feature,
  FeatureCollection,
  LineString,
  MultiLineString,
  MultiPoint,
  MultiPolygon,
  Point,
  Polygon,
} from "geojson";
import { Layer, Source, type LayerProps } from "react-map-gl/maplibre";

type LayerGeometry = {
  circle: Point | MultiPoint;
  line: LineString | MultiLineString;
  fill: Polygon | MultiPolygon;
};

type GeometryLayer<Type extends keyof LayerGeometry> = Omit<
  Extract<LayerProps, { type: Type }>,
  "source" | "source-layer"
> & {
  id: string;
  /** Use a GeoJSON property as the rendered feature ID, including string IDs. */
  promoteId?: string;
  data:
    | LayerGeometry[Type]
    | Feature<LayerGeometry[Type]>
    | FeatureCollection<LayerGeometry[Type]>;
};

export type GeoJsonLayerProps = {
  [Type in keyof LayerGeometry]: GeometryLayer<Type>;
}[keyof LayerGeometry];

export function GeoJsonLayer({ data, promoteId, ...layer }: GeoJsonLayerProps) {
  return (
    <Source
      key={JSON.stringify([layer.id, promoteId])}
      promoteId={promoteId}
      tolerance={layer.type === "line" ? 0 : undefined}
      type="geojson"
      data={data}
    >
      <Layer key={layer.type} {...layer} />
    </Source>
  );
}
