import "maplibre-gl/dist/maplibre-gl.css";
import {
  CameraInsets,
  CameraMoved,
  type FocusInsets,
} from "./camera/camera-insets";
import { useRef, type ReactNode, type Ref } from "react";
import Map, {
  NavigationControl,
  type MapMouseEvent,
  type MapProps,
  type MapRef,
} from "react-map-gl/maplibre";

type BaseMapProps = Pick<
  MapProps,
  | "attributionControl"
  | "initialViewState"
  | "interactiveLayerIds"
  | "onClick"
  | "onMoveEnd"
  | "styleDiffing"
  | "onRender"
  | "onError"
> & {
  mapStyle: NonNullable<MapProps["mapStyle"]>;
  focusInsets: FocusInsets;
  ref?: Ref<MapRef>;
  children?: ReactNode;
};

const pickPadding = 6;

function nearbyFeatures(event: MapMouseEvent, layerIds: string[] = []) {
  const {
    target: map,
    point: { x, y },
  } = event;
  const layers = layerIds.filter((id) => map.getLayer(id));
  if (!layers.length) return [];
  const features = map.queryRenderedFeatures(
    [
      [x - pickPadding, y - pickPadding],
      [x + pickPadding, y + pickPadding],
    ],
    { layers },
  );
  // Give the nearest marker priority over the route drawn through it.
  let nearestIndex = -1;
  let nearestDistance = Infinity;
  for (const [index, feature] of features.entries()) {
    if (feature.geometry.type !== "Point") continue;
    const [lng, lat] = feature.geometry.coordinates;
    const point = map.project([lng, lat]);
    const distance = Math.hypot(point.x - x, point.y - y);
    if (distance < nearestDistance) {
      nearestIndex = index;
      nearestDistance = distance;
    }
  }
  if (nearestIndex > 0) features.unshift(...features.splice(nearestIndex, 1));
  return features;
}

export function BaseMap({
  children,
  focusInsets,
  interactiveLayerIds,
  onClick,
  ...props
}: BaseMapProps) {
  const moved = useRef(false);
  return (
    <Map
      styleDiffing={false}
      {...props}
      onMouseMove={(event) => {
        event.target.getCanvas().style.cursor = nearbyFeatures(
          event,
          interactiveLayerIds,
        ).length
          ? "pointer"
          : "";
      }}
      onMouseOut={(event) => {
        event.target.getCanvas().style.cursor = "";
      }}
      onClick={(event) => {
        if (!onClick) return;
        event.features = nearbyFeatures(event, interactiveLayerIds);
        onClick(event);
      }}
      onMoveStart={(event) => {
        if (event.originalEvent?.type !== "resize") moved.current = true;
      }}
    >
      <NavigationControl position="top-right" showCompass={false} />
      <CameraInsets.Provider value={focusInsets}>
        <CameraMoved.Provider value={moved}>{children}</CameraMoved.Provider>
      </CameraInsets.Provider>
    </Map>
  );
}
