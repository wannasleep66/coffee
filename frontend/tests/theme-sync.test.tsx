// @vitest-environment jsdom
import { useComputedColorScheme } from "@mantine/core";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { UIProvider } from "../src/app/providers/ui";
import { MapPreferences } from "../src/features/map/ui/map-preferences";

const key = "mantine-color-scheme-value";

function Preferences() {
  const theme = useComputedColorScheme("light");
  return (
    <MapPreferences
      dark={theme === "dark"}
      value="streets"
      onChange={() => {}}
    />
  );
}

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("keeps the latest theme when another tab's storage events arrive late", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  render(
    <UIProvider>
      <Preferences />
    </UIProvider>,
  );
  const button = screen.getByRole("button", { name: "Тёмная тема" });
  fireEvent.click(button);
  expect(localStorage.getItem(key)).toBe("dark");

  // Another tab selected light, then dark, before this tab handled either event.
  function receive(value: string) {
    act(() => {
      window.dispatchEvent(
        new StorageEvent("storage", {
          key,
          newValue: value,
          storageArea: localStorage,
        }),
      );
    });
  }
  const write = vi.spyOn(Storage.prototype, "setItem");
  receive("light");
  expect(button.getAttribute("aria-pressed")).toBe("true");
  expect(localStorage.getItem(key)).toBe("dark");
  receive("dark");
  expect(write).not.toHaveBeenCalled();

  localStorage.setItem(key, "light");
  write.mockClear();
  receive("light");
  expect(button.getAttribute("aria-pressed")).toBe("false");
  expect(write).not.toHaveBeenCalled();
});
