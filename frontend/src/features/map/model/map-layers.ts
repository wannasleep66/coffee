import { createContext } from "react";
import type { ComponentProps } from "react";
import type { BaseMap } from "@/shared/ui/map";

export type MapLayerProps = Pick<
  ComponentProps<typeof BaseMap>,
  "children" | "interactiveLayerIds" | "onClick"
>;

// The active route supplies its layers and picking handler to the persistent map.
export const MapLayerContext = createContext<
  (layers: MapLayerProps | null) => void
>(() => {});
