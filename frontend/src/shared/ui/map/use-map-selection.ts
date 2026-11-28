import { useMemo, useState } from "react";
import type { Feature, Geometry } from "geojson";
import type { MapMouseEvent } from "react-map-gl/maplibre";

export type SelectableFeature<G extends Geometry = Geometry> = Feature<G> & {
  id: string | number;
};
type Identity = { layerId: string; id: SelectableFeature["id"] };

export function useMapSelection<T extends SelectableFeature>(
  layers: Readonly<Record<string, readonly T[]>>,
) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const geometry: T["geometry"] | undefined = identity
    ? layers[identity.layerId]?.find((item) => item.id === identity.id)
        ?.geometry
    : undefined;
  const selection = useMemo(
    () => (identity && geometry ? { ...identity, geometry } : null),
    [identity, geometry],
  );

  function select(target: Identity | null) {
    setIdentity(target);
  }

  function onClick(event: MapMouseEvent) {
    const hit = event.features?.find((feature) => feature.id != null);
    select(hit?.id != null ? { layerId: hit.layer.id, id: hit.id } : null);
  }

  return {
    selection,
    select,
    mapProps: { interactiveLayerIds: Object.keys(layers), onClick },
  };
}
