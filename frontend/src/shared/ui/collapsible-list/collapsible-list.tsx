import { Group, Stack, Text } from "@mantine/core";
import { type ReactNode, useId, useState } from "react";
import { DisclosureButton } from "./disclosure-button";

export function CollapsibleList({
  title,
  count,
  countSeparator = " · ",
  actions,
  children,
}: {
  title: string;
  count: number;
  countSeparator?: string;
  actions?: ReactNode;
  children: () => ReactNode;
}) {
  const listId = useId();
  const [userExpanded, setUserExpanded] = useState<boolean | null>(null);
  const expanded = userExpanded ?? count <= 5;
  const label = title + countSeparator + count;
  return (
    <Stack gap="xs">
      <Group justify="space-between" gap="xs">
        {count ? (
          <DisclosureButton
            expanded={expanded}
            controls={listId}
            onToggle={() => setUserExpanded(!expanded)}
          >
            {label}
          </DisclosureButton>
        ) : (
          <Text fw={700}>{label}</Text>
        )}
        {actions}
      </Group>
      <div id={listId} hidden={!count || !expanded}>
        {!!count && expanded && <Stack gap="xs">{children()}</Stack>}
      </div>
    </Stack>
  );
}
