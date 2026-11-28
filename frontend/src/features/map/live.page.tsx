import { useState } from "react";
import { Alert, Anchor, Button, Stack, Text } from "@mantine/core";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { FeedConnection, LiveTraffic, RunPicker, useLiveRun } from "./live";
import { readMapLink, routes, type MapLink } from "@/shared/model/routes";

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
