import { Skeleton, Stack } from "@mantine/core";

export function SkeletonRows({
  count = 3,
  height = 54,
}: {
  count?: number;
  height?: number;
}) {
  return (
    <Stack gap={8} aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} height={height} radius={8} />
      ))}
    </Stack>
  );
}
