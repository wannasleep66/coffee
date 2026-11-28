import { Button, Group, Loader, Skeleton, Stack, Text } from "@mantine/core";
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
  failure,
  retry = query.refetch,
  retryLabel = "Повторить",
}: {
  query: ReadState;
  source: string;
  loading: string;
  failure: string;
  retry?: () => unknown;
  retryLabel?: string;
}) {
  const online = useOnline();
  const saved = query.data !== undefined;
  if (online && !saved && !query.isError)
    return (
      <Stack role="status" gap="sm" w="100%">
        <Group gap="xs">
          <Loader size="xs" />
          <Text size="sm" fw={600}>
            {loading}
          </Text>
        </Group>
        {[0, 1].map((row) => (
          <Stack gap="xs" key={row} aria-hidden="true">
            <Skeleton circle height={40} />
            <Skeleton height={8} />
            <Skeleton height={8} />
            <Skeleton height={8} width="78%" />
          </Stack>
        ))}
      </Stack>
    );
  if (online && !query.isError && !query.isFetching) return null;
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
          : query.isError
            ? failure
            : "Обновляем данные…"}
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
      {(!online || query.isError) && (
        <Button
          variant="default"
          size="compact-sm"
          style={{ alignSelf: "start" }}
          disabled={online && query.isFetching}
          onClick={() => void retry()}
        >
          {retryLabel}
        </Button>
      )}
    </Stack>
  );
}
