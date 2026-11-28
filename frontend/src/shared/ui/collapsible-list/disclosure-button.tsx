import { AccordionChevron, UnstyledButton } from "@mantine/core";
import type { ReactNode } from "react";
import classes from "./collapsible-list.module.css";

export function DisclosureButton({
  children,
  expanded,
  controls,
  onToggle,
}: {
  children: ReactNode;
  expanded: boolean;
  controls: string;
  onToggle: () => void;
}) {
  return (
    <UnstyledButton
      type="button"
      className={classes.ListToggle}
      aria-expanded={expanded}
      aria-controls={controls}
      onClick={onToggle}
    >
      <AccordionChevron aria-hidden="true" />
      {children}
    </UnstyledButton>
  );
}
