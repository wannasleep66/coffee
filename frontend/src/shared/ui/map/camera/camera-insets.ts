import { createContext, type RefObject } from "react";
import type { PaddingOptions } from "maplibre-gl";

export type FocusInsets = Required<PaddingOptions>;

// Panels only affect where a selected feature is framed.
export const CameraInsets = createContext<FocusInsets>({
  left: 0,
  right: 0,
  top: 0,
  bottom: 0,
});

export const CameraMoved = createContext<RefObject<boolean>>({
  current: false,
});

export function focusOffset(insets: FocusInsets): [number, number] {
  return [(insets.left - insets.right) / 2, (insets.top - insets.bottom) / 2];
}
