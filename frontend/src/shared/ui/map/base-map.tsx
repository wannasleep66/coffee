import "maplibre-gl/dist/maplibre-gl.css";
import {
  CameraInsets,
  CameraMoved,
  type FocusInsets,
} from "./camera/camera-insets";
import { useRef, type ReactNode, type Ref } from "react";
import Map, {
  NavigationControl,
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

export function BaseMap({ children, focusInsets, ...props }: BaseMapProps) {
  const moved = useRef(false);
  return (
    <Map
      styleDiffing={false}
      {...props}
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
