import { Button, Select, Paper, Portal } from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import type { LiveRun } from "../domain/live-run";
import type { usePlayback } from "../model/use-playback";
import { pauseIcon, playIcon } from "./assets";
import classes from "./timeline.module.css";

export function Timeline({
  run,
  playback,
  timezone,
  archiveId,
}: {
  run: LiveRun;
  playback: ReturnType<typeof usePlayback>;
  timezone?: string;
  archiveId?: string;
}) {
  const { at, start, end, available, playing, live, speed, gaps } = playback;
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const duration = end - start;
  const percent = (v: number) =>
    Math.min(100, Math.max(0, ((v - start) * 100) / duration));
  return (
    <Portal>
      <Paper
        data-playback-timeline
        component="section"
        aria-label="Таймлайн"
        withBorder
        className={classes.Clock}
      >
        <header>
          <button
            className={classes.Play}
            disabled={!available || (!live && duration <= 0)}
            aria-label={live || playing ? "Пауза" : "Воспроизвести"}
            onClick={playback.toggle}
          >
            <img src={live || playing ? pauseIcon : playIcon} alt="" />
          </button>
          <div>
            <small>{live ? "Время симуляции" : "Время записи"}</small>
            <strong>
              <time dateTime={new Date(at).toISOString()}>
                {time.format(at)}
              </time>
            </strong>
          </div>
          {live ? (
            <b>Эфир</b>
          ) : (
            <Select
              aria-label="Скорость воспроизведения"
              size="xs"
              value={String(speed)}
              allowDeselect={false}
              w={76}
              data={[0.5, 1, 2, 4, 8].map((v) => ({
                value: String(v),
                label: v + "×",
              }))}
              onChange={(value) => value && playback.setSpeed(Number(value))}
            />
          )}
          {archiveId && (
            <Button
              size="compact-xs"
              variant="default"
              component={Link}
              to={routes.archiveFor(archiveId)}
            >
              К прогонам
            </Button>
          )}
          {run.state === "running" && !live && (
            <Button
              size="compact-xs"
              variant="default"
              onClick={playback.goLive}
            >
              В эфир
            </Button>
          )}
        </header>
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
            {duration > 0 && gaps.length > 0 && (
              <div className={classes.Gaps}>
                {gaps.flatMap(({ bus, intervals }) =>
                  intervals.map((gap) => {
                    const from = Math.max(start, gap.from),
                      to = Math.min(end, gap.to);
                    if (from >= to) return null;
                    const label =
                      "Потеря GPS · " +
                      bus.bus_id +
                      " · " +
                      time.format(from) +
                      " – " +
                      time.format(to);
                    return (
                      <button
                        key={JSON.stringify([bus.run_trip_id, from])}
                        aria-label={label}
                        title={label}
                        style={{
                          left: percent(from) + "%",
                          width: percent(to) - percent(from) + "%",
                        }}
                        onClick={() => playback.seek((from + to) / 2)}
                      />
                    );
                  }),
                )}
              </div>
            )}
            <footer>
              <time>{time.format(start)}</time>
              {gaps.length > 0 && <span>Потеря GPS</span>}
              <time>{time.format(end)}</time>
            </footer>
          </>
        ) : (
          <small>Пока нет записи для просмотра.</small>
        )}
      </Paper>
    </Portal>
  );
}
