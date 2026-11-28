import type { StyleSpecification } from "maplibre-gl";

export type Basemap = "streets" | "scheme";
export const cityView = { longitude: 65.54, latitude: 57.15, zoom: 13 };

function scheme(dark: boolean): StyleSpecification {
  const background = dark ? "#202e3b" : "#eaf0f0";
  return {
    version: 8,
    name: dark ? "Схема · Тёмная" : "Схема · Светлая",
    sources: {
      openmaptiles: {
        type: "vector",
        url: "https://tiles.openfreemap.org/planet",
      },
    },
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    layers: [
      {
        id: "background",
        type: "background",
        paint: { "background-color": background },
      },
      {
        id: "parks",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "park",
        paint: { "fill-color": dark ? "#293f39" : "#d6e7dc" },
      },
      {
        id: "water",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "water",
        paint: { "fill-color": dark ? "#243f54" : "#c6dfea" },
      },
      {
        id: "main-roads",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        filter: [
          "in",
          "class",
          "motorway",
          "trunk",
          "primary",
          "secondary",
          "tertiary",
        ],
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": dark ? "#526779" : "#ffffff",
          "line-width": [
            "interpolate",
            ["linear"],
            ["zoom"],
            6,
            0.7,
            15,
            3.5,
            19,
            8,
          ],
        },
      },
      {
        id: "places",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "place",
        layout: {
          "text-field": ["coalesce", ["get", "name:ru"], ["get", "name"]],
          "text-font": ["Noto Sans Regular"],
          "text-size": 12,
          "text-letter-spacing": 0.08,
          "symbol-sort-key": ["get", "rank"],
        },
        paint: {
          "text-color": dark ? "#d2dfeb" : "#405d72",
          "text-halo-color": background,
          "text-halo-width": 1.5,
        },
      },
    ],
  };
}

export const basemapStyles = {
  light: {
    streets: "https://tiles.openfreemap.org/styles/liberty",
    scheme: scheme(false),
  },
  dark: {
    streets: "https://tiles.openfreemap.org/styles/dark",
    scheme: scheme(true),
  },
};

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
