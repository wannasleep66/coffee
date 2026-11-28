import "@mantine/core/styles.css";
import { Chevron } from "@/shared/ui/chevron";
import {
  createTheme,
  Modal,
  MantineProvider,
  type CSSVariablesResolver,
} from "@mantine/core";
import type { PropsWithChildren } from "react";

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
      defaultProps: { icon: <Chevron />, "aria-label": "Закрыть окно" },
    }),
  },
});

export function UIProvider({ children }: PropsWithChildren) {
  return (
    <MantineProvider theme={theme} cssVariablesResolver={mapTheme}>
      {children}
    </MantineProvider>
  );
}
