import { useState } from "react";
import { Alert, Anchor, Button, Stack, Text } from "@mantine/core";
import { Link, useLocation, useSearchParams } from "react-router-dom";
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
}: {
  runId: string;
  session: Session | null;
  link: MapLink;
  connect: (token: string) => void;
}) {
  const location = useLocation();
  const { run, error, connected, refresh, subscription } = useLiveRun(runId);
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
      {run?.state === "running" && (
        <FeedConnection connected={connected} connect={connect} />
      )}
      {error && (
        <Alert color="red" role="alert">
          {error}{" "}
          <Button variant="subtle" onClick={refresh}>
            Повторить
          </Button>
        </Alert>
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
      {!run && !error && <Text role="status">Загружаем эфир…</Text>}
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
          <LiveTraffic key={location.key} run={run} runId={runId} link={link} />
        </>
      )}
    </Stack>
  );
}

export function Component() {
  const [session, setSession] = useState<Session | null>(null);
  const [params, setParams] = useSearchParams();
  const link = readMapLink(params);
  const runId = link?.runId ?? null;
  return (
    <Stack>
      <RunPicker
        runId={runId}
        choose={(id) => setParams(id ? { run_id: id } : {})}
      />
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
