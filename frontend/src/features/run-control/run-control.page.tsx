import { rqClient } from "@/shared/api/instance";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { routes } from "@/shared/model/routes";

import { Alert, Button, Stack } from "@mantine/core";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { useTripChoices } from "./model/use-trip-choices";
import { ManageRun } from "./ui/manage-run";

export function Component() {
  const catalog = useTripChoices();
  const [params] = useSearchParams();
  const sourceId = params.get("source_run_id");
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    { params: { path: { run_id: sourceId ?? "" } } },
    { enabled: !!sourceId },
  );
  if (sourceId !== null) {
    const run = detail.data;
    return (
      <Stack>
        {sourceId && (
          <QueryStatus
            query={detail}
            source="Исходный прогон"
            loading="Загружаем сохранённые настройки…"
            skeleton={<SkeletonRows height={54} count={4} />}
            failure="Не удалось открыть исходный прогон."
          />
        )}
        {run?.source === "simulation" && run.settings ? (
          <ManageRun
            key={run.run_id}
            catalog={catalog}
            source={{ ...run, settings: run.settings }}
          />
        ) : (
          <>
            {(!sourceId || run) && (
              <Alert>
                Для этого прогона нет сохранённых настроек симуляции.
              </Alert>
            )}
            <Button
              component={Link}
              to={sourceId ? routes.archiveFor(sourceId) : routes.archive}
              variant="default"
            >
              К прогонам
            </Button>
          </>
        )}
      </Stack>
    );
  }
  if (params.get("mode") === "import")
    return <Navigate replace to={routes.trackImport} />;
  return <ManageRun catalog={catalog} />;
}
