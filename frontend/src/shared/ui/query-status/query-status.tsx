import { Button, Skeleton, Stack, Text } from "@mantine/core";
import type { ReactNode } from "react";
import { useOnline } from "@/shared/model/use-online";

type ReadState = {
  data: unknown;
  dataUpdatedAt: number;
  isFetching: boolean;
  isError: boolean;
  refetch: () => unknown;
};

const timestamp = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "medium",
});

export function QueryStatus({
  query,
  source,
  loading,
  skeleton,
  failure,
  retry = query.refetch,
  retryLabel = "Повторить",
}: {
  query: ReadState;
  source: string;
  loading?: string;
  skeleton?: ReactNode;
  failure: string;
  retry?: () => unknown;
  retryLabel?: string;
}) {
  const online = useOnline();
  const saved = query.data !== undefined;
  if (online && !saved && !query.isError)
    return loading ? (
      <div role="status" aria-label={loading}>
        {skeleton ?? <Skeleton height={18} width="65%" />}
      </div>
    ) : null;
  if (online && !query.isError) return null;
  return (
    <Stack gap={4}>
      <Text
        size="sm"
        role={online && query.isError ? "alert" : "status"}
        c={online && query.isError ? "red" : "dimmed"}
      >
        {source} ·{" "}
        {!online
          ? saved
            ? "Доступно для чтения."
            : "Для этих данных ещё нет снимка."
          : failure}
        {saved && (
          <>
            {" "}
            Снимок ·{" "}
            <time dateTime={new Date(query.dataUpdatedAt).toISOString()}>
              {timestamp.format(query.dataUpdatedAt)}
            </time>
          </>
        )}
      </Text>

      <Button
        variant="default"
        size="compact-sm"
        style={{ alignSelf: "start" }}
        disabled={online && query.isFetching}
        onClick={() => void retry()}
      >
        {retryLabel}
      </Button>
    </Stack>
  );
}
