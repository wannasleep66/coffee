import { useComputedColorScheme } from "@mantine/core";

const colors = {
  light: {
    plan: "#1775cb",
    timetable: "#176ac0",
    stopRing: "#0d72d0",
    casing: "#f7fbfe",
    secondary: "#6887a8",
    track: "#008778",
    deviation: "#cf3453",
    gap: "#b47123",
    stop: "#ffffff",
    selected: "#e8590c",
  },
  dark: {
    plan: "#59adfb",
    timetable: "#59adfb",
    stopRing: "#59adfb",
    casing: "#172532",
    secondary: "#9db4d4",
    track: "#47d2b4",
    deviation: "#ff7189",
    gap: "#fcb66b",
    stop: "#18232e",
    selected: "#ffac68",
  },
};

export function useMapColors() {
  return colors[useComputedColorScheme("light")];
}
