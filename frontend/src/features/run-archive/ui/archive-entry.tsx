import { Chevron } from "@/shared/ui/chevron";
import { RunStateChip } from "./run-state-chip";
import { ArchiveParameters } from "./archive-parameters";
import { useState } from "react";
import { Link, useNavigate, type To } from "react-router-dom";
import { Button, Group, Text } from "@mantine/core";
import { StopRun } from "@/features/run-control";
import { RunExport } from "@/features/run-export";
import {
  eventNames,
  LiveMapButton,
  RunMapPreview,
  useRunSnapshot,
  useDetectedEvents,
} from "@/features/map";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";
import { sources } from "../model/use-run-archive";
import classes from "../run-archive.module.css";

const tripStates = {
  scheduled: "По плану",
  running: "На линии",
  completed: "Завершён",
  interrupted: "Прерван",
  failed: "Ошибка",
};

export function ArchiveEntry({ runId, back }: { runId: string; back: To }) {
  const navigate = useNavigate();
  const [allEvents, setAllEvents] = useState(false);
  const [cursor, setCursor] = useState<string>();
  const params = { path: { run_id: runId } };
  const detail = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}",
    { params },
    {
      refetchInterval: (q) =>
        q.state.data?.state === "running" ? 5000 : false,
    },
  );
  const run = detail.data;
  const { query: snapshot, plans, clock } = useRunSnapshot(runId);
  const interval = run?.state === "running" ? 5000 : false;
  const events = useDetectedEvents(runId, { refetchInterval: interval });
  const results = rqClient.useQuery(
    "get",
    "/api/analytics",
    { params: { query: { run_id: runId, cursor, limit: 100 } } },
    { refetchInterval: interval },
  );
  const verdicts = new Map(
    results.data?.trips.map((t) => [
      t.run_trip_id,
      t.verdict === "pass" ? "Зачёт" : t.verdict === "fail" ? "Незачёт" : null,
    ]),
  );
  const laps = new Map(
    run?.assignments.map((trip) => [trip.run_trip_id, trip.lap]),
  );
  const trips = results.data?.trips.length
    ? results.data.trips
    : (run?.assignments ?? []);
  const sortedEvents = events.data
    ?.slice()
    .sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at));
  const date = new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "long",
    timeZone: plans[0]?.timezone,
  });
  return (
    <section className={`${classes.Archive} ${classes.Detail}`}>
      <header>
        <div>
          <h1 title={runId}>Прогон № {runId.slice(0, 8)}</h1>
          {run && (
            <p>
              {date.format(Date.parse(run.recorded_from ?? run.created_at))}
              {run.recorded_from &&
                " · " + clock(run.recorded_from).slice(0, 5)}
              {run.recorded_to && "–" + clock(run.recorded_to).slice(0, 5)} ·{" "}
              {sources[run.source]}
            </p>
          )}
        </div>
        <Button component={Link} to={back} variant="default" size="xs">
          Назад
        </Button>
      </header>
      <QueryStatus
        query={detail}
        source="Подробности прогона"
        loading="Загружаем подробности…"
        skeleton={<SkeletonRows height={44} />}
        failure="Не удалось загрузить подробности."
      />
      {run && (
        <>
          {snapshot.data && (
            <RunMapPreview
              key={runId}
              snapshot={snapshot.data}
              plans={plans}
              selectBus={(bus) =>
                void navigate(
                  run.state === "running"
                    ? routes.liveFor(runId, bus.run_trip_id)
                    : routes.recordingFor(runId, bus.run_trip_id),
                )
              }
            />
          )}
          <RunStateChip state={run.state} detail />
          <Group gap={8}>
            {run.recorded_from && (
              <Button
                component={Link}
                variant="filled"
                color="#176ac0"
                to={routes.recordingFor(runId)}
              >
                Открыть запись с начала
              </Button>
            )}
            {run.state === "running" && <LiveMapButton runId={runId} />}
            {run.source === "simulation" && (
              <Button
                component={Link}
                to={routes.repeatFor(runId)}
                variant="default"
              >
                Повторить настройки
              </Button>
            )}
            <RunExport runId={runId} label="Выгрузить" />
          </Group>
          {!run.recorded_from && (
            <Text size="sm">Пока нет записи для просмотра.</Text>
          )}
          {run.source === "import" && (
            <Text size="sm" c="dimmed">
              Импортированный трек нельзя повторить как симуляцию.
            </Text>
          )}
          {run.state === "running" && <StopRun runId={runId} />}
          <ArchiveParameters run={run} />
          <h2>События и результаты</h2>
          <QueryStatus
            query={events}
            source="Обнаруженные события"
            loading="Загружаем события…"
            skeleton={<SkeletonRows count={2} />}
            failure="Не удалось загрузить события."
          />
          {(allEvents ? sortedEvents : sortedEvents?.slice(0, 2))?.map((e) => (
            <Link
              key={e.run_trip_id + "/" + e.event_id}
              className={classes.Row}
              to={routes.eventOnMap(runId, e.run_trip_id, e)}
            >
              <span>
                <strong>
                  {eventNames[e.kind]} · {clock(e.started_at, e.run_trip_id)}
                  {e.ended_at &&
                    e.ended_at !== e.started_at &&
                    "–" + clock(e.ended_at, e.run_trip_id)}
                </strong>
                <small>
                  Рейс {e.trip_id} · автобус {e.bus_id}
                  {verdicts.get(e.run_trip_id) &&
                    " · " + verdicts.get(e.run_trip_id)}
                </small>
              </span>
              <Chevron direction="right" />
            </Link>
          ))}
          {sortedEvents?.length === 0 && (
            <Text size="sm" c="dimmed">
              Обнаруженных событий нет.
            </Text>
          )}
          {sortedEvents && sortedEvents.length > 2 && (
            <button
              className={classes.TextAction}
              aria-expanded={allEvents}
              onClick={() => setAllEvents(!allEvents)}
            >
              {allEvents
                ? "Свернуть события"
                : `Все события · ${sortedEvents.length}`}
            </button>
          )}
          <QueryStatus
            query={results}
            source="Результаты рейсов"
            loading="Загружаем результаты…"
            failure="Не удалось загрузить результаты."
          />
          <Group gap={8}>
            <Button
              component={Link}
              variant="default"
              size="xs"
              to={
                routes.analytics + "?" + new URLSearchParams({ run_id: runId })
              }
            >
              Сверка прогона
            </Button>
          </Group>
          {results.data && (
            <p>
              С зачётом {results.data.totals.passed} · с незачётом{" "}
              {results.data.totals.failed}
            </p>
          )}
          <Group gap={8}>
            {trips.map((t) => (
              <Button
                key={t.run_trip_id}
                size="xs"
                variant="default"
                component={Link}
                to={routes.reportFor(runId, t.run_trip_id)}
              >
                Рейс {t.trip_id} · {t.bus_id}
                {laps.get(t.run_trip_id)
                  ? ` · круг ${laps.get(t.run_trip_id)}`
                  : ""}{" "}
                ·{" "}
                {verdicts.get(t.run_trip_id) ??
                  ("state" in t ? tripStates[t.state] : "Без вердикта")}
              </Button>
            ))}
          </Group>
          {results.data?.next_cursor && (
            <Button
              variant="subtle"
              onClick={() => setCursor(results.data?.next_cursor ?? undefined)}
            >
              Ещё результаты
            </Button>
          )}
          {cursor && (
            <Button variant="subtle" onClick={() => setCursor(undefined)}>
              К первым результатам
            </Button>
          )}
        </>
      )}
    </section>
  );
}
