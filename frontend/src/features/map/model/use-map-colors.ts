import { useComputedColorScheme } from "@mantine/core";

const colors = {
  light: {
    plan: "#0d72d0",
    track: "#008476",
    buses: ["#008476", "#ae3ec9", "#c55316", "#6741d9", "#087f5b", "#a61e4d"],
    deviation: "#d5415a",
    gap: "#9c641b",
    stop: "#ffffff",
    selected: "#e8590c",
  },
  dark: {
    plan: "#56aeff",
    track: "#49d6ba",
    buses: ["#49d6ba", "#e599f7", "#ffa86b", "#bda9ff", "#7be6ab", "#ffc0de"],
    deviation: "#ff6f88",
    gap: "#f4af60",
    stop: "#18232e",
    selected: "#ffac68",
  },
};

export function useMapColors() {
  return colors[useComputedColorScheme("light")];
}
