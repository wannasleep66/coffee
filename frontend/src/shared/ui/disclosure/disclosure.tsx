import { Accordion, type AccordionControlProps } from "@mantine/core";
import type { ReactNode } from "react";
import classes from "./disclosure.module.css";

export function Disclosure({
  label,
  defaultOpened = false,
  controlProps,
  children,
}: {
  label: ReactNode;
  defaultOpened?: boolean;
  controlProps?: AccordionControlProps;
  children: ReactNode;
}) {
  return (
    <Accordion
      variant="filled"
      defaultValue={defaultOpened ? "details" : null}
      keepMounted
      keepMountedMode="display-none"
      classNames={classes}
    >
      <Accordion.Item value="details">
        <Accordion.Control {...controlProps}>{label}</Accordion.Control>
        <Accordion.Panel>{children}</Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
