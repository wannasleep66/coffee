import "maplibre-gl/dist/maplibre-gl.css";
import type { ReactNode, Ref } from "react";
import Map, {
  NavigationControl,
  type MapProps,
  type MapRef,
} from "react-map-gl/maplibre";

type BaseMapProps = Pick<
  MapProps,
  | "attributionControl"
  | "initialViewState"
  | "padding"
  | "interactiveLayerIds"
  | "onClick"
  | "onMoveEnd"
  | "styleDiffing"
  | "onRender"
  | "onError"
> & {
  mapStyle: NonNullable<MapProps["mapStyle"]>;
  ref?: Ref<MapRef>;
  children?: ReactNode;
};

export function BaseMap({ children, ...props }: BaseMapProps) {
  return (
    <Map styleDiffing={false} {...props}>
      <NavigationControl position="top-right" showCompass={false} />
      {children}
    </Map>
  );
}
