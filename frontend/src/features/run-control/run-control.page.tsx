import { rqClient } from "@/shared/api/instance";
import { QueryStatus } from "@/shared/ui/query-status";
import { routes } from "@/shared/model/routes";

import { Alert, Button, Stack } from "@mantine/core";
import { Link, useSearchParams } from "react-router-dom";
import { useTripChoices } from "./model/use-trip-choices";
import { ImportTrack } from "./ui/import-track";
import { ManageRun } from "./ui/manage-run";

export function Component() {
  const catalog = useTripChoices();
  const [params, setParams] = useSearchParams();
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
              К архиву
            </Button>
          </>
        )}
      </Stack>
    );
  }
  return (
    <Stack>
      <ManageRun catalog={catalog} />
      <Button variant="default" onClick={() => setParams({ mode: "import" })}>
        Импортировать трек
      </Button>
      {params.get("mode") === "import" && (
        <ImportTrack
          catalog={catalog}
          close={() => setParams({}, { replace: true })}
        />
      )}
    </Stack>
  );
}
