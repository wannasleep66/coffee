import { Button, Group, Select, Text } from "@mantine/core";
import { useInfiniteQuery } from "@tanstack/react-query";
import { fetchClient } from "@/shared/api/instance";

export function RunPicker({
  runId,
  choose,
}: {
  runId: string | null;
  choose: (id: string | null) => void;
}) {
  const runs = useInfiniteQuery({
    queryKey: ["running-runs"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam, signal }) => {
      const { data } = await fetchClient.GET("/api/runs", {
        params: { query: { state: "running", cursor: pageParam ?? undefined } },
        signal,
      });
      if (!data) throw new Error("Список прогонов недоступен.");
      return data;
    },
    getNextPageParam: (page) => page.next_cursor,
    refetchInterval: 30_000,
  });
  const ids = new Set(
    runs.data?.pages.flatMap((page) => page.items.map((item) => item.run_id)),
  );
  if (runId) ids.add(runId);
  return (
    <Group align="end">
      <Select
        label="Прогон"
        searchable
        placeholder="Выберите прогон"
        data={[...ids]}
        value={runId}
        onChange={choose}
        nothingFoundMessage="Прогон не найден"
      />
      {runs.hasNextPage && (
        <Button
          variant="light"
          loading={runs.isFetchingNextPage}
          onClick={() => void runs.fetchNextPage()}
        >
          Ещё прогоны
        </Button>
      )}
      {runs.isPending && <Text role="status">Загружаем прогоны…</Text>}
      {runs.isError && (
        <Group>
          <Text role="alert">Список прогонов недоступен.</Text>
          <Button variant="subtle" onClick={() => void runs.refetch()}>
            Повторить
          </Button>
        </Group>
      )}
      {runs.isSuccess && !ids.size && (
        <Text>Сейчас нет активных прогонов.</Text>
      )}
    </Group>
  );
}
