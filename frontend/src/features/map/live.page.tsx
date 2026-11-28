import { QueryStatus } from "@/shared/ui/query-status";
import { type ReactNode, useState } from "react";
import { Alert, Anchor, Stack, Text } from "@mantine/core";
import {
  Link,
  useLocation,
  useSearchParams,
  useOutletContext,
} from "react-router-dom";
import { FeedConnection, LiveTraffic, RunPicker, useLiveRun } from "./live";
import { readMapLink, routes, type MapLink } from "@/shared/model/routes";

import { RunExport } from "@/features/run-export";
import { rqClient } from "@/shared/api/instance";
import { useRealtime } from "@/shared/model/realtime";

type Session = { id: number; token: string };
function RunFeed({
  runId,
  session,
  link,
  connect,
  picker,
}: {
  runId: string;
  session: Session | null;
  link: MapLink;
  connect: (token: string) => void;
  picker: ReactNode;
}) {
  const location = useLocation();
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const {
    run,
    dataUpdatedAt,
    fetching,
    error,
    connected,
    refresh,
    subscription,
  } = useLiveRun(runId);
  // Recorded datasets remain available when the live feed or map history is offline.
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    {
      params: { path: { run_id: runId } },
    },
    { enabled: !!error && !run },
  );
  const assignments = run?.buses ?? detail.data?.assignments;
  useRealtime(
    session
      ? {
          ...subscription,
          sessionId: String(session.id),
          getSessionToken: () => session.token,
        }
      : null,
  );
  return (
    <Stack>
      {!run && (
        <>
          <header>
            <strong>Эфир</strong>
            {toggle}
          </header>
          {picker}
        </>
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
      {error && !run && (
        <QueryStatus
          query={detail}
          source="Назначения прогона"
          loading="Загружаем назначения…"
          failure="Не удалось загрузить назначения."
        />
      )}
      {run && (
        <LiveTraffic key={location.key} run={run} runId={runId} link={link} />
      )}
      <details>
        <summary>Параметры прогона</summary>
        <Stack gap="xs">
          {run && picker}
          {run?.state === "running" && (
            <FeedConnection connected={connected} connect={connect} />
          )}
          {assignments && (
            <RunExport
              key={link.tripId ?? ""}
              runId={runId}
              assignments={assignments}
              initialTripId={
                assignments.find((trip) => trip.run_trip_id === link.tripId)
                  ?.run_trip_id
              }
            />
          )}

          {run && (
            <>
              {run.state !== "running" && (
                <Text role="status">
                  {
                    {
                      completed: "Прогон завершён.",
                      stopped: "Прогон остановлен.",
                      failed: "Прогон завершился с ошибкой.",
                    }[run.state]
                  }
                </Text>
              )}
              <Anchor component={Link} to={routes.summaryFor(runId)}>
                Сводка прогона
              </Anchor>
            </>
          )}
        </Stack>
      </details>
    </Stack>
  );
}

export function Component() {
  const [session, setSession] = useState<Session | null>(null);
  const [params, setParams] = useSearchParams();
  const link = readMapLink(params);
  const runId = link?.runId ?? null;
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const picker = (
    <RunPicker
      runId={runId}
      choose={(id) => setParams(id ? { run_id: id } : {})}
    />
  );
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
          {picker}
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
      {link && runId && (
        <RunFeed
          key={runId}
          runId={runId}
          link={link}
          picker={picker}
          session={session}
          connect={(token) =>
            setSession((previous) => ({
              id: (previous?.id ?? 0) + 1,
              token,
            }))
          }
        />
      )}
    </Stack>
  );
}
