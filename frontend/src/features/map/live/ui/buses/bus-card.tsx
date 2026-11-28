import { Anchor, Button, Paper, Stack, Text, Title } from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import type { Bus } from "../../domain/live-run";
import { speed, connection, tripState } from "./bus-labels";

export function BusCard({
  bus,
  routeName,
  showTripState,
  timezone,
  following,
  toggleFollowing,
}: {
  bus: Bus;
  routeName: string;
  showTripState: boolean;
  timezone?: string;
  following: boolean;
  toggleFollowing: () => void;
}) {
  return (
    <Paper withBorder p="sm" component="section" aria-label="Карточка автобуса">
      <Stack gap={4}>
        <Title order={3}>Автобус {bus.bus_id}</Title>
        <Text>
          Маршрут {routeName} · рейс {bus.trip_id}
        </Text>
        <Text>
          {showTripState && tripState[bus.state] + " · "}
          {connection[bus.connection]}
        </Text>
        <Text>
          {bus.connection === "lost" ? "Последняя скорость" : "Скорость"} ·{" "}
          {speed(bus)}
        </Text>
        {bus.last_point && (
          <Text size="sm">
            Последняя точка ·{" "}
            {new Date(bus.last_point.observed_at).toLocaleTimeString("ru-RU", {
              timeZone: timezone,
            })}
          </Text>
        )}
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
      </Stack>
    </Paper>
  );
}
