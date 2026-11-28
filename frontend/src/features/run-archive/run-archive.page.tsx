import { Chevron } from "@/shared/ui/chevron";
import { RunStateChip } from "./ui/run-state-chip";
import { type ReactNode, useState } from "react";
import {
  Link,
  useLocation,
  useOutletContext,
  useSearchParams,
} from "react-router-dom";
import { Alert, Button, Group, Stack, Text } from "@mantine/core";
import { ImportTrack, StopRun } from "@/features/run-control";
import { routes } from "@/shared/model/routes";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { QueryStatus } from "@/shared/ui/query-status";
import { ArchiveEntry } from "./ui/archive-entry";
import { ArchiveSearch } from "./ui/archive-search";
import { useRunArchive, sources } from "./model/use-run-archive";
import classes from "./run-archive.module.css";

function ArchiveList() {
  const archive = useRunArchive();
  const { state } = useLocation();
  const [params, setParams] = useSearchParams();
  const { toggle } = useOutletContext<{ toggle: ReactNode }>();
  const [filtering, setFiltering] = useState(false);
  const createdId =
    typeof state?.createdRunId === "string" ? state.createdRunId : "";
  const filtered = Object.keys(archive.filters).length > 0;
  const showCreated = Boolean(
    createdId &&
    !archive.invalid &&
    !archive.cursor &&
    !filtered &&
    !archive.items?.some((r) => r.run_id === createdId),
  );
  const created = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    { params: { path: { run_id: createdId } } },
    { enabled: showCreated },
  );
  const {
    created_from: from,
    created_to: to,
    route_id: route,
    ...other
  } = archive.filters;
  const dateLabel = (v: string) => new Date(v).toLocaleDateString("ru-RU");
  const dateRange =
    from && to
      ? dateLabel(from) ===
        dateLabel(new Date(Date.parse(to) - 1).toISOString())
        ? dateLabel(from)
        : dateLabel(from) +
          " – " +
          dateLabel(new Date(Date.parse(to) - 1).toISOString())
      : from
        ? "С " + dateLabel(from)
        : to
          ? "До " + dateLabel(to)
          : "Все даты";
  function row(run: RunSchemas["RunSummary"]) {
    return (
      <div key={run.run_id}>
        <Link
          className={classes.Row}
          to={routes.archiveFor(run.run_id, params)}
        >
          <span>
            <strong title={run.run_id}>Прогон {run.run_id}</strong>
            <small>
              {new Date(run.created_at).toLocaleString("ru-RU")} ·{" "}
              {run.route_ids.join(", ")} · Автобусов {run.bus_count} ·{" "}
              {sources[run.source]}
            </small>
          </span>
          <RunStateChip state={run.state} />
          <Chevron direction="right" />
        </Link>
        {run.state === "running" && (
          <Group gap={8} mt={4} className={classes.RunActions}>
            <Button
              variant="filled"
              color="#aa3344"
              component={Link}
              to={routes.liveFor(run.run_id)}
            >
              Открыть эфир на карте
            </Button>
            <StopRun runId={run.run_id} variant="default" />
          </Group>
        )}
      </div>
    );
  }
  return (
    <section className={classes.Archive}>
      <header>
        <div>
          <h1>Прогоны</h1>
          <p>Записи, сценарии и результаты</p>
        </div>
        {toggle}
      </header>
      <Group gap="xs" className={classes.Actions}>
        <Button component={Link} to={routes.runControl}>
          Новый прогон
        </Button>
        <Button
          variant="subtle"
          onClick={() => {
            const next = new URLSearchParams(params);
            next.set("mode", "import");
            setParams(next);
          }}
        >
          Проверить GPS-трек
        </Button>
      </Group>
      {params.get("mode") === "import" && (
        <ImportTrack
          close={() => {
            const next = new URLSearchParams(params);
            next.delete("mode");
            setParams(next, { replace: true });
          }}
        />
      )}
      <h2>Список прогонов</h2>
      <Group gap="xs">
        <Button variant="default" size="xs" onClick={() => setFiltering(true)}>
          {dateRange}
        </Button>
        <Button variant="default" size="xs" onClick={() => setFiltering(true)}>
          {route ? "Маршрут " + route : "Все маршруты"}
        </Button>
        <Button variant="default" size="xs" onClick={() => setFiltering(true)}>
          Фильтры прогонов
          {Object.keys(other).length > 0 && " · " + Object.keys(other).length}
        </Button>
        {(filtered || archive.invalid) && (
          <Button size="xs" variant="subtle" onClick={() => archive.search({})}>
            Сбросить фильтры
          </Button>
        )}
      </Group>
      {filtering && (
        <ArchiveSearch
          filters={archive.filters}
          search={archive.search}
          close={() => setFiltering(false)}
        />
      )}
      {archive.invalid ? (
        <Alert color="red">
          Проверьте параметры поиска и повторите запрос.
        </Alert>
      ) : (
        <QueryStatus
          query={archive.query}
          source="Прогоны"
          loading="Загружаем прогоны…"
          failure="Не удалось загрузить прогоны."
        />
      )}
      {showCreated && (
        <QueryStatus
          query={created}
          source="Новый прогон"
          loading="Загружаем созданный прогон…"
          failure="Не удалось загрузить созданный прогон."
        />
      )}
      <Stack gap="xs">
        {showCreated && created.data && row(created.data)}
        {archive.items?.map(row)}
      </Stack>
      {!archive.query.isError &&
        archive.items?.length === 0 &&
        !showCreated && (
          <Text size="sm">По заданным условиям прогонов нет.</Text>
        )}
      {archive.hasNext && (
        <Button variant="default" onClick={archive.next}>
          Следующая страница
        </Button>
      )}
      {archive.cursor && (
        <Button
          variant="subtle"
          onClick={() => archive.search(archive.filters)}
        >
          К началу списка
        </Button>
      )}
    </section>
  );
}

export function Component() {
  const [params] = useSearchParams();
  const id = params.get("run_id")?.trim();
  if (!id) return <ArchiveList />;
  const listParams = new URLSearchParams(params);
  listParams.delete("run_id");
  return (
    <ArchiveEntry
      key={id}
      runId={id}
      back={{ pathname: routes.archive, search: listParams.toString() }}
    />
  );
}
