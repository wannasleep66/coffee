import { Alert, Button, Stack, Text } from "@mantine/core";
import { Link, Navigate } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";

export function Component() {
  const runs = rqClient.useQuery("get", "/api/runs", {
    params: { query: { state: "running", limit: 1 } },
  });
  if (runs.isPending) return <Text role="status">Ищем активный прогон…</Text>;
  if (runs.isError)
    return (
      <Alert color="red" role="alert">
        Не удалось загрузить активный прогон.{" "}
        <Button variant="subtle" onClick={() => void runs.refetch()}>
          Повторить
        </Button>
      </Alert>
    );
  const active = runs.data.items[0];
  if (active) return <Navigate replace to={routes.summaryFor(active.run_id)} />;
  return (
    <Stack>
      <Text>Сейчас нет активных прогонов.</Text>
      <Button component={Link} to={routes.runControl}>
        Создать прогон
      </Button>
      <Button component={Link} to={routes.plan} variant="default">
        Открыть план маршрута
      </Button>
    </Stack>
  );
}
