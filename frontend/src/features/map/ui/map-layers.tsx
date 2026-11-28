import { useContext, useLayoutEffect } from "react";
import { MapLayerContext, type MapLayerProps } from "../model/map-layers";

export function MapLayers(props: MapLayerProps) {
  const setLayers = useContext(MapLayerContext);
  useLayoutEffect(() => {
    setLayers(props);
    return () => setLayers(null);
  }, [props, setLayers]);
  return null;
}
