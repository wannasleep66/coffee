import { Group, Paper, Stack, Text, Title } from "@mantine/core";
import { eventNames, MapWidget, PublicRunLayers } from "@/features/map";
import { rqClient } from "@/shared/api/instance";
import { Brand } from "@/shared/ui/brand";
import { QueryStatus } from "@/shared/ui/query-status";
import { SummaryMetrics } from "./ui/summary-metrics";
import classes from "./ui/summary-panel.module.css";

import layout from "./public.module.css";

const clock = new Intl.DateTimeFormat("ru-RU", {
  timeStyle: "medium",
  timeZone: "Asia/Yekaterinburg",
});

export function Component() {
  const query = rqClient.useQuery("get", "/api/public/summary", undefined, {
    refetchInterval: 5000,
  });
  const summary = query.data;
  return (
    <MapWidget showLegend={false}>
      {summary && (
        <PublicRunLayers
          route_lines={summary.route_lines}
          buses={summary.buses}
        />
      )}
      <Paper
        component="aside"
        aria-label="Сводка"
        className={`${layout.Panel} ${classes.SummaryPanel}`}
        withBorder
        radius="lg"
        p="lg"
      >
        <Group component="header">
          <Title order={1}>Сводка</Title>
          <Brand />
        </Group>
        <QueryStatus
          query={query}
          source="Сводка"
          loading="Загружаем сводку…"
          failure="Не удалось загрузить сводку."
        />
        {query.isSuccess && !summary && (
          <div className={classes.Empty}>
            <h2>Прогон ещё не запущен</h2>
            <p>Здесь появятся автобусы на линии и последние события.</p>
          </div>
        )}
        {summary && (
          <>
            <Text size="sm">
              Время симуляции ·{" "}
              <time dateTime={summary.simulation_at}>
                {clock.format(Date.parse(summary.simulation_at))}
              </time>
            </Text>
            <SummaryMetrics
              busesOnLine={summary.buses_on_line}
              busCount={summary.bus_count}
              openDeviations={summary.open_deviations}
              passed={summary.passed}
              failed={summary.failed}
            />
            <section className={classes.Events}>
              <h2>Последние события</h2>
              {summary.recent_events.length === 0 && <p>Пока нет событий.</p>}
              {summary.recent_events.map((e, i) => (
                <Group key={i} justify="space-between" py="xs">
                  <Stack gap={0}>
                    <strong>{eventNames[e.kind]}</strong>
                    <Text size="sm" c="dimmed">
                      Автобус {e.bus_id} · маршрут {e.route_id}
                    </Text>
                  </Stack>
                  <time dateTime={e.started_at}>
                    {clock.format(Date.parse(e.started_at))}
                  </time>
                </Group>
              ))}
            </section>
          </>
        )}
      </Paper>
    </MapWidget>
  );
}
