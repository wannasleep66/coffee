import { Anchor, Button, Group, Stack } from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import type { Bus } from "../../domain/live-run";
import { speed, connection, tripState } from "./bus-labels";

import { BusStops } from "./bus-stops";
import classes from "../../live-traffic.module.css";

export function BusCard({
  bus,
  routeName,
  replayAt,
  selectStop,
  timezone,
  following,
  toggleFollowing,
}: {
  bus: Bus;
  routeName: string;
  replayAt?: number;
  selectStop: (id: string) => void;
  timezone?: string;
  following: boolean;
  toggleFollowing: () => void;
}) {
  return (
    <Stack component="section" aria-label="Карточка автобуса" gap="sm">
      <dl className={classes.Facts}>
        <dt>Маршрут</dt>
        <dd>{routeName}</dd>
        {replayAt === undefined && (
          <>
            <dt>Состояние рейса</dt>
            <dd>{tripState[bus.state]}</dd>
          </>
        )}
        <dt>Связь</dt>
        <dd>{connection[bus.connection]}</dd>
        <dt>{bus.connection === "lost" ? "Последняя скорость" : "Скорость"}</dt>
        <dd>{speed(bus)}</dd>
        {bus.last_point && (
          <>
            <dt>Последняя точка</dt>
            <dd>
              <time dateTime={bus.last_point.observed_at}>
                {new Date(bus.last_point.observed_at).toLocaleTimeString(
                  "ru-RU",
                  { timeZone: timezone },
                )}
              </time>
            </dd>
          </>
        )}
      </dl>
      <Group gap="sm">
        <Button
          size="compact-sm"
          variant={following ? "light" : "default"}
          onClick={toggleFollowing}
        >
          {following ? "Остановить слежение" : "Следить за автобусом"}
        </Button>
        <Anchor
          component={Link}
          to={routes.reportFor(bus.run_id, bus.run_trip_id)}
        >
          Открыть отчёт по рейсу
        </Anchor>
      </Group>
      <BusStops bus={bus} replayAt={replayAt} selectStop={selectStop} />
    </Stack>
  );
}
