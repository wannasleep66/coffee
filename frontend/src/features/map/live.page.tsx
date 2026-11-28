import { RunStateChip } from "@/features/run-archive";
import { QueryStatus } from "@/shared/ui/query-status";
import type { ReactNode } from "react";
import { Alert, Anchor, Group, Stack } from "@mantine/core";
import {
  Link,
  useLocation,
  useSearchParams,
  useOutletContext,
} from "react-router-dom";
import { LiveTraffic, RunPicker, useLiveRun } from "./live";
import { readMapLink, routes, type MapLink } from "@/shared/model/routes";

import { RunExport } from "@/features/run-export";
import { StopRun } from "@/features/run-control";

function RunFeed({ runId, link }: { runId: string; link: MapLink }) {
  const location = useLocation();
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const { run, dataUpdatedAt, fetching, error, refresh } = useLiveRun(runId);
  return (
    <Stack>
      {!run && (
        <header>
          <strong>Эфир</strong>
          {toggle}
        </header>
      )}
      <QueryStatus
        source="Эфир"
        loading="Загружаем эфир…"
        failure={error ?? "Не удалось обновить эфир."}
        query={{
          data: run,
          dataUpdatedAt,
          isFetching: fetching,
          isError: Boolean(error),
          refetch: refresh,
        }}
      />
      {run && (
        <LiveTraffic
          key={location.key}
          run={run}
          runId={runId}
          link={link}
          runAction={
            <Group gap={8}>
              <span role="status" aria-label="Состояние прогона">
                <RunStateChip state={run.state} />
              </span>
              {run.state === "running" && (
                <StopRun runId={runId} onStopped={refresh} />
              )}
            </Group>
          }
        />
      )}
      <RunExport runId={runId} />
    </Stack>
  );
}

export function Component() {
  const [params, setParams] = useSearchParams();
  const link = readMapLink(params);
  const runId = link?.runId ?? null;
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  return (
    <Stack>
      {!runId && (
        <>
          <header
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <h1>Эфир</h1>
            {toggle}
          </header>
          <RunPicker choose={(id) => setParams(id ? { run_id: id } : {})} />
          <Anchor component={Link} to={routes.plan}>
            План маршрутов
          </Anchor>
        </>
      )}
      {!link && (
        <Alert color="red" role="alert">
          Некорректная ссылка на карту. Выберите прогон или проверьте параметры
          ссылки.
        </Alert>
      )}
      {link && runId && <RunFeed key={runId} runId={runId} link={link} />}
    </Stack>
  );
}
