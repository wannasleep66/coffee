import { Alert } from "@mantine/core";
import type { ReactNode } from "react";
import {
  Link,
  useOutletContext,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { RunObservation } from "@/features/map";
import { RunExport } from "@/features/run-export";
import { readMapLink, routes } from "@/shared/model/routes";
import classes from "./run-archive.module.css";

export function Component() {
  const { runId = "" } = useParams();
  const [params] = useSearchParams();
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const link = readMapLink(params);
  return (
    <section className={classes.Archive}>
      <header>
        <h1 title={runId}>Прогон № {runId.slice(0, 8)}</h1>
        {toggle}
      </header>
      <Link to={routes.archiveFor(runId)}>К карточке прогона</Link>
      {link ? (
        <>
          <RunObservation
            key={runId + params.toString()}
            runId={runId}
            link={link.at === null ? { ...link, replay: true } : link}
          />
          <RunExport runId={runId} />
        </>
      ) : (
        <Alert color="red" role="alert">
          Некорректная ссылка на запись прогона.
        </Alert>
      )}
    </section>
  );
}
