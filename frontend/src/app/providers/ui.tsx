import "@mantine/core/styles.css";
import {
  createTheme,
  localStorageColorSchemeManager,
  type MantineColorSchemeManager,
  Modal,
  MantineProvider,
  type CSSVariablesResolver,
} from "@mantine/core";
import { type PropsWithChildren, useState } from "react";

const mapTheme: CSSVariablesResolver = () => ({
  variables: {},
  light: {
    "--mantine-color-body": "#ffffff",
    "--mantine-color-text": "#172637",
    "--mantine-color-dimmed": "#526a80",
    "--mantine-color-default-border": "#dce4eb",
    "--mantine-color-blue-light": "#e8f3ff",
    "--mantine-color-blue-light-color": "#176ac0",
  },
  dark: {
    "--mantine-color-body": "#18232e",
    "--mantine-color-text": "#eff5fb",
    "--mantine-color-dimmed": "#b7c7d6",
    "--mantine-color-default": "#202e3c",
    "--mantine-color-default-hover": "#26394b",
    "--mantine-color-default-border": "#344658",
    "--mantine-color-blue-light": "#243e58",
    "--mantine-color-blue-light-color": "#8bc5ff",
  },
});

const theme = createTheme({
  components: {
    ModalCloseButton: Modal.CloseButton.extend({
      defaultProps: { "aria-label": "Закрыть окно" },
    }),
  },
});

function createColorSchemeManager(): MantineColorSchemeManager {
  const key = "coffee-color-scheme";
  const storage = localStorageColorSchemeManager({ key });
  // Older tabs can still write to Mantine's shared key. Import it only once.
  try {
    if (window.localStorage.getItem(key) === null) {
      storage.set(localStorageColorSchemeManager().get("light"));
    }
  } catch {
    // Mantine keeps the current tab's theme in memory when storage is blocked.
  }
  let receiving = false;

  return {
    ...storage,
    subscribe(onUpdate) {
      storage.subscribe(() => {
        // Queued events can describe older choices. Apply the current preference.
        receiving = true;
        try {
          onUpdate(storage.get("light"));
        } finally {
          receiving = false;
        }
      });
    },
    set(value) {
      // Mantine calls set for both button clicks and subscription updates.
      if (!receiving) storage.set(value);
    },
  };
}

export function UIProvider({ children }: PropsWithChildren) {
  const [colorSchemeManager] = useState(createColorSchemeManager);
  return (
    <MantineProvider
      theme={theme}
      cssVariablesResolver={mapTheme}
      colorSchemeManager={colorSchemeManager}
    >
      {children}
    </MantineProvider>
  );
}
