import "@mantine/core/styles.css";
import { MantineProvider } from "@mantine/core";
import type { PropsWithChildren } from "react";

export function UIProvider({ children }: PropsWithChildren) {
  return <MantineProvider>{children}</MantineProvider>;
}
