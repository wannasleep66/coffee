import { Alert } from "@mantine/core";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";
import { readMapLink, routes } from "@/shared/model/routes";
import { RunObservation } from "@/features/map";
import { RunExport } from "@/features/run-export";
import { Dashboard, SummaryPanel } from "./ui/summary-panel";

export function Component() {
  const { runId = "" } = useParams();
  const [params] = useSearchParams();
  const observation = params.get("view") === "map";
  const link = readMapLink(params);
  if (observation && link && (link.replay || link.at !== null))
    return <Navigate replace to={routes.observationFor(runId, params)} />;
  return (
    <SummaryPanel runId={runId} title={observation ? "Наблюдение" : "Сводка"}>
      {observation ? (
        <>
          <Link to={routes.summaryFor(runId)}>К показателям</Link>
          {link ? (
            <RunObservation
              key={runId + params.toString()}
              runId={runId}
              liveOnly
              link={link}
            />
          ) : (
            <Alert color="red" role="alert">
              Некорректная ссылка на событие прогона.
            </Alert>
          )}
          {link && <RunExport runId={runId} />}
        </>
      ) : (
        <Dashboard key={runId} runId={runId} />
      )}
    </SummaryPanel>
  );
}
