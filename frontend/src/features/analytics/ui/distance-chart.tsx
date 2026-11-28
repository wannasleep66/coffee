import { Box, Stack, Text, Title } from "@mantine/core";
import type { RunSchemas } from "@/shared/api/schema";

const meters = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const left = 47,
  right = 364,
  top = 12,
  bottom = 112;
const blue = "var(--mantine-color-blue-7)";
const orange = "var(--mantine-color-orange-8)";

export function DistanceChart({
  chart,
  timezone,
}: {
  chart: RunSchemas["Chart"];
  timezone?: string;
}) {
  const clock = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    timeStyle: "medium",
  });
  const { distances, episodes, route_tolerance_m: threshold } = chart;
  if (!distances.length && !episodes.length)
    return (
      <Stack gap="xs">
        <Title order={3} size="h5">
          Расстояние до трассы
        </Title>
        <Text>Нет измерений расстояния.</Text>
      </Stack>
    );
  let start = Infinity,
    end = -Infinity,
    maximum = threshold;
  for (const sample of distances) {
    const at = Date.parse(sample.at);
    start = Math.min(start, at);
    end = Math.max(end, at);
    maximum = Math.max(maximum, sample.distance_m ?? 0);
  }
  for (const episode of episodes) {
    start = Math.min(start, Date.parse(episode.started_at));
    end = Math.max(end, Date.parse(episode.ended_at ?? episode.started_at));
  }
  const x = (time: number) =>
    start === end
      ? (left + right) / 2
      : left + ((time - start) / (end - start)) * (right - left);
  const y = (distance: number) =>
    bottom - (distance / maximum) * (bottom - top);
  const lines: string[] = [];
  const estimates: string[] = [];
  let previous = "";
  let previousEstimated = false;
  for (const sample of distances) {
    if (sample.distance_m === null || sample.quality === "unconfirmed") {
      previous = "";
      continue;
    }
    const pos = `${x(Date.parse(sample.at)).toFixed(2)} ${y(sample.distance_m).toFixed(2)}`;
    const estimated = sample.quality === "estimated";
    const path =
      estimated || (previous && previousEstimated) ? estimates : lines;
    path.push(previous ? `M${previous}L${pos}` : `M${pos}h0.1`);
    previous = pos;
    previousEstimated = estimated;
  }

  return (
    <Stack gap="xs">
      <Title order={3} size="h5">
        Расстояние до трассы
      </Title>
      <Text size="xs">
        Синяя линия — измерения GPS, оранжевая — оценка. Пунктир — порог{" "}
        {meters.format(threshold)} м. Красным выделены интервалы сходов.
      </Text>
      <Box
        component="svg"
        viewBox="0 0 376 140"
        w="100%"
        role="img"
        aria-label={`Расстояние до трассы во времени, порог ${threshold} м, интервалов схода: ${episodes.length}`}
      >
        {episodes.map((episode) => {
          const from = x(Date.parse(episode.started_at));
          const to = x(episode.ended_at ? Date.parse(episode.ended_at) : end);
          return (
            <rect
              key={episode.event_id}
              x={from}
              y={top}
              width={Math.max(2, to - from)}
              height={bottom - top}
              fill="var(--mantine-color-red-2)"
            >
              <title>
                {clock.format(Date.parse(episode.started_at))} —{" "}
                {episode.ended_at
                  ? clock.format(Date.parse(episode.ended_at))
                  : "продолжается"}
              </title>
            </rect>
          );
        })}
        <path
          d={`M${left} ${top}V${bottom}H${right}`}
          fill="none"
          stroke="var(--mantine-color-gray-5)"
        />
        <g fontSize="11" fill="currentColor">
          <text x={left - 6} y={top + 5} textAnchor="end">
            {meters.format(maximum)} м
          </text>
          <text x={left - 6} y={bottom} textAnchor="end">
            0 м
          </text>
          <text x={left} y={133}>
            {clock.format(start)}
          </text>
          {end !== start && (
            <text x={right} y={133} textAnchor="end">
              {clock.format(end)}
            </text>
          )}
        </g>
        <path
          d={lines.join(" ")}
          stroke={blue}
          strokeWidth="2.5"
          strokeLinecap="round"
          fill="none"
        />
        <path
          d={estimates.join(" ")}
          stroke={orange}
          strokeWidth="2.5"
          strokeLinecap="round"
          fill="none"
        />
        <line
          x1={left}
          x2={right}
          y1={y(threshold)}
          y2={y(threshold)}
          stroke="var(--mantine-color-orange-text)"
          strokeDasharray="5 4"
        />
      </Box>
      {episodes.map((e) => (
        <Text key={e.event_id} c="red" size="xs">
          {clock.format(Date.parse(e.started_at))} –{" "}
          {e.ended_at ? clock.format(Date.parse(e.ended_at)) : "продолжается"} ·
          сход · {meters.format(e.max_distance_m)} м
        </Text>
      ))}
    </Stack>
  );
}
