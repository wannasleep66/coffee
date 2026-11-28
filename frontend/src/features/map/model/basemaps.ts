import type { StyleSpecification } from "maplibre-gl";

export function neutralStyle(dark: boolean): StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [
      {
        id: "offline-background",
        type: "background",
        paint: { "background-color": dark ? "#202e3b" : "#eaf0f0" },
      },
    ],
  };
}
