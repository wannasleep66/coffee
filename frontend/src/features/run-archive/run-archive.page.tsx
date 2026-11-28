import { Alert, Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { Link, useSearchParams } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";

export function Component() {
  const [params, setParams] = useSearchParams();
  const cursor = params.get("cursor") || undefined;
  const runs = rqClient.useQuery("get", "/api/runs", {
    params: { query: { cursor } },
  });
  const next = runs.data?.next_cursor;
  return (
    <Stack>
      <Title order={2}>Архив прогонов</Title>
      {runs.isPending && <Text role="status">Загружаем прогоны…</Text>}
      {runs.isError && (
        <Alert color="red" role="alert">
          Не удалось загрузить архив.{" "}
          <Button variant="subtle" onClick={() => void runs.refetch()}>
            Повторить
          </Button>
        </Alert>
      )}
      {runs.data?.items.map((run) => (
        <Anchor
          key={run.run_id}
          component={Link}
          to={routes.recordingFor(run.run_id)}
        >
          Прогон {run.run_id} ·{" "}
          {new Date(run.created_at).toLocaleString("ru-RU")} · Открыть запись
        </Anchor>
      ))}
      {runs.data?.items.length === 0 && <Text>Прогонов пока нет.</Text>}
      {next && (
        <Button variant="light" onClick={() => setParams({ cursor: next })}>
          Следующая страница
        </Button>
      )}
      {cursor && (
        <Button variant="subtle" onClick={() => setParams({})}>
          К началу списка
        </Button>
      )}
    </Stack>
  );
}
