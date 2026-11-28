import {
  Button,
  Group,
  NativeSelect,
  Paper,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import type { LiveRun } from "../domain/live-run";
import type { usePlayback } from "../model/use-playback";
import classes from "./timeline.module.css";

export function Timeline({
  run,
  playback,
  timezone,
}: {
  run: LiveRun;
  playback: ReturnType<typeof usePlayback>;
  timezone?: string;
}) {
  const { at, start, end, available, playing, live, speed, gaps } = playback;
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const duration = end - start;
  const percent = (value: number) =>
    Math.min(100, Math.max(0, ((value - start) * 100) / duration));
  return (
    <Paper component="section" aria-label="Таймлайн" withBorder p="sm">
      <Stack gap="xs">
        <Group justify="space-between">
          <Title order={3}>Таймлайн</Title>
          <Text>
            {live ? "Эфир" : "Запись"} ·{" "}
            <time dateTime={new Date(at).toISOString()}>{time.format(at)}</time>
          </Text>
        </Group>
        {available ? (
          <>
            <input
              className={classes.Timeline}
              type="range"
              aria-label="Время просмотра"
              aria-valuetext={time.format(at)}
              min={0}
              max={Math.ceil(duration / 1000)}
              step={1}
              value={Math.round((at - start) / 1000)}
              disabled={duration <= 0}
              onChange={(e) =>
                playback.seek(start + e.currentTarget.valueAsNumber * 1000)
              }
            />
            {duration > 0 &&
              gaps.map(({ bus, intervals }) => (
                <div key={bus.run_trip_id}>
                  <Text size="xs" c="dimmed">
                    Потеря GPS · {bus.bus_id}
                  </Text>
                  <div className={classes.Gaps}>
                    {intervals.map((gap) => {
                      const from = Math.max(start, gap.from);
                      const to = Math.min(end, gap.to);
                      if (from >= to) return null;
                      const label = `Потеря GPS · ${bus.bus_id} · ${time.format(from)} — ${time.format(to)}`;
                      return (
                        <button
                          type="button"
                          key={from}
                          aria-label={label}
                          title={label}
                          style={{
                            left: percent(from) + "%",
                            width: percent(to) - percent(from) + "%",
                          }}
                          onClick={() => playback.seek((from + to) / 2)}
                        />
                      );
                    })}
                  </div>
                </div>
              ))}
            <Group justify="space-between">
              <Text size="xs">{time.format(start)}</Text>
              <Text size="xs">{time.format(end)}</Text>
            </Group>
            <Group gap="xs">
              <Button
                variant="light"
                disabled={duration <= 0}
                onClick={playback.toggle}
              >
                {live || playing ? "Пауза" : "Воспроизвести"}
              </Button>
              <NativeSelect
                aria-label="Скорость воспроизведения"
                value={speed}
                size="xs"
                data={[0.5, 1, 2, 4, 8].map((value) => ({
                  value: String(value),
                  label: value + "×",
                }))}
                onChange={(event) =>
                  playback.setSpeed(Number(event.currentTarget.value))
                }
              />
              {run.state === "running" && !live && (
                <Button variant="subtle" onClick={playback.goLive}>
                  Вернуться в эфир
                </Button>
              )}
            </Group>
          </>
        ) : (
          <Text size="sm">Пока нет записи для просмотра.</Text>
        )}
      </Stack>
    </Paper>
  );
}
