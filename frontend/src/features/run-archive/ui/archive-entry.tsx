import { useState } from "react";
import { Link, type To } from "react-router-dom";
import { Button, Group, Text } from "@mantine/core";
import { describeEvent, StopRun } from "@/features/run-control";
import { RunExport } from "@/features/run-export";
import {
  eventNames,
  RunMapPreview,
  useRunSnapshot,
  useDetectedEvents,
} from "@/features/map";
import { QueryStatus } from "@/shared/ui/query-status";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { kinds, states, sources } from "../model/use-run-archive";
import classes from "../run-archive.module.css";

const date = new Intl.DateTimeFormat("ru-RU", { dateStyle: "long" });
const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const tripStates = {
  scheduled: "По плану",
  running: "На линии",
  completed: "Завершён",
  interrupted: "Прерван",
  failed: "Ошибка",
};

function Parameters({ run }: { run: RunSchemas["RunDetail"] }) {
  const motion = run.settings?.motion;
  const r = run.rules;
  return (
    <>
      <h2>Параметры и действовавшие правила</h2>
      <dl className={classes.Rules}>
        <dt>Движение</dt>
        <dd>
          Автобусов {run.bus_count}
          {motion && (
            <>
              {" "}
              · GPS каждые {motion.gps_interval_s} с · до{" "}
              {number.format(motion.max_speed_mps * 3.6)} км/ч
            </>
          )}
        </dd>
        <dt>Сход с трассы</dt>
        <dd>
          Порог {r.route_tolerance_m} м ·{" "}
          {r.fail_on_deviation ? "незачёт при сходе" : "допускается для зачёта"}
        </dd>
        <dt>Расписание</dt>
        <dd>
          −{r.early_tolerance_s} / +{r.late_tolerance_s} с · от{" "}
          {number.format(r.min_confirmed_fraction * 100)}% подтверждений
        </dd>
      </dl>
      <details>
        <summary>Все параметры и события сценария</summary>
        <dl className={classes.Rules}>
          <dt>ID прогона</dt>
          <dd>{run.run_id}</dd>
          <dt>Маршруты</dt>
          <dd>{run.route_ids.join(", ")}</dd>
          <dt>Радиус остановки</dt>
          <dd>{r.stop_radius_m} м</dd>
          <dt>Допустимый разрыв GPS</dt>
          <dd>{r.max_gps_gap_s} с</dd>
          <dt>Допуск сопоставления</dt>
          <dd>{r.match_tolerance_s} с</dd>
          <dt>Незачёт при нарушении расписания</dt>
          <dd>{r.fail_on_schedule_violation ? "Да" : "Нет"}</dd>
          {motion && (
            <>
              <dt>Разгон / торможение</dt>
              <dd>
                {motion.acceleration_mps2} / {motion.braking_mps2} м/с²
              </dd>
              <dt>Стоянка</dt>
              <dd>{motion.dwell_s} с</dd>
              <dt>Разброс скорости / координат</dt>
              <dd>
                {motion.speed_variation_mps} м/с · {motion.gps_jitter_m} м
              </dd>
            </>
          )}
        </dl>
        {run.generated_scenario?.map((e) => (
          <p key={e.scenario_id}>
            {kinds[e.kind]} · автобус {e.bus_id} · {describeEvent(e)} ·
            случайное событие
          </p>
        ))}
        {run.settings?.scenario.length
          ? run.settings.scenario.map((e) => (
              <p key={e.scenario_id}>
                {kinds[e.kind]} · автобус {e.bus_id} · {describeEvent(e)}
              </p>
            ))
          : !run.generated_scenario?.length && <p>Событий сценария нет.</p>}
      </details>
    </>
  );
}

export function ArchiveEntry({ runId, back }: { runId: string; back: To }) {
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
  return (
    <section className={classes.Archive}>
      <header>
        <div>
          <h1 title={runId}>Прогон {runId.slice(0, 8)}</h1>
          {run && (
            <p>
              {date.format(Date.parse(run.created_at))} ·{" "}
              {run.recorded_from && clock(run.recorded_from)}
              {run.recorded_to && "–" + clock(run.recorded_to)} ·{" "}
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
        failure="Не удалось загрузить подробности."
      />
      {run && (
        <>
          {snapshot.data && (
            <RunMapPreview snapshot={snapshot.data} plans={plans} />
          )}
          <b className={classes.State}>{states[run.state]}</b>
          <Group gap="xs">
            {run.recorded_from && (
              <Button component={Link} to={routes.recordingFor(runId)}>
                Открыть запись с начала
              </Button>
            )}
            {run.state === "running" && (
              <Button component={Link} to={routes.liveFor(runId)}>
                Открыть эфир на карте
              </Button>
            )}
            {run.source === "simulation" && (
              <Button
                component={Link}
                to={routes.repeatFor(runId)}
                variant="default"
              >
                Повторить настройки
              </Button>
            )}
            <RunExport runId={runId} assignments={run.assignments} />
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
          <Parameters run={run} />
          <h2>События и результаты</h2>
          <QueryStatus
            query={events}
            source="Обнаруженные события"
            loading="Загружаем события…"
            failure="Не удалось загрузить события."
          />
          {events.data?.length === 0 && <p>Обнаруженных событий нет.</p>}
          {events.data?.map((e) => (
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
              <span aria-hidden="true">›</span>
            </Link>
          ))}
          <QueryStatus
            query={results}
            source="Результаты рейсов"
            loading="Загружаем результаты…"
            failure="Не удалось загрузить результаты."
          />
          {results.data && (
            <p>
              С зачётом {results.data.totals.passed} · с незачётом{" "}
              {results.data.totals.failed}
            </p>
          )}
          <Group gap="xs">
            {(results.data?.trips.length
              ? results.data.trips
              : run.assignments
            ).map((t) => (
              <Button
                key={t.run_trip_id}
                size="xs"
                variant="default"
                component={Link}
                to={routes.reportFor(runId, t.run_trip_id)}
              >
                Рейс {t.trip_id} · {t.bus_id} ·{" "}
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
          <Group gap="xs">
            <Button
              component={Link}
              variant="default"
              size="xs"
              to={routes.summaryFor(runId)}
            >
              Сводка прогона
            </Button>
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
        </>
      )}
    </section>
  );
}
