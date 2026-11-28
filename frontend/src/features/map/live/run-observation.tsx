import { Stack } from "@mantine/core";
import { Navigate } from "react-router-dom";
import { LiveTraffic } from "./live-traffic";
import { useLiveRun } from "./model/use-live-run";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { routes, type MapLink } from "@/shared/model/routes";

export function RunObservation({
  runId,
  link,
  liveOnly = false,
}: {
  runId: string;
  link: MapLink;
  liveOnly?: boolean;
}) {
  const { run, dataUpdatedAt, fetching, error, refresh } = useLiveRun(runId);
  if (run === null)
    return (
      <Navigate replace to={liveOnly ? routes.overview : routes.archive} />
    );
  if (liveOnly && run && run.state !== "running")
    return <Navigate replace to={routes.overview} />;
  return (
    <Stack>
      <QueryStatus
        source={liveOnly ? "Эфир" : "Запись прогона"}
        loading={liveOnly ? "Загружаем эфир…" : "Загружаем запись…"}
        skeleton={<SkeletonRows />}
        failure={error ?? "Не удалось загрузить данные прогона."}
        query={{
          data: run,
          dataUpdatedAt,
          isFetching: fetching,
          isError: Boolean(error),
          refetch: refresh,
        }}
      />
      {run && (
        <LiveTraffic run={run} runId={runId} link={link} liveOnly={liveOnly} />
      )}
    </Stack>
  );
}
