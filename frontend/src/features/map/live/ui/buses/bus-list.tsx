import { QueryStatus } from "@/shared/ui/query-status";
import { useState } from "react";
import {
  Anchor,
  Badge,
  Button,
  Group,
  Paper,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { rqClient } from "@/shared/api/instance";
import type { Bus } from "../../domain/live-run";
import { speed, connection } from "./bus-labels";
import { BusCard } from "./bus-card";

export function BusList({
  buses,
  selected,
  select,
  showTripState,
  timezone,
  following,
  toggleFollowing,
}: {
  buses: Bus[];
  selected?: Bus;
  select: (bus: Bus) => void;
  showTripState: boolean;
  timezone?: string;
  following: boolean;
  toggleFollowing: () => void;
}) {
  const [search, setSearch] = useState("");
  const catalog = rqClient.useQuery("get", "/api/routes");
  const names = new Map(
    catalog.data?.map((route) => [route.route_id, route.name]),
  );
  const routeName = (id: string) => names.get(id) ?? id;
  const needle = search.trim().toLocaleLowerCase();
  const groups = new Map<string, Bus[]>();
  for (const bus of buses) {
    const fields = [
      bus.bus_id,
      bus.route_id,
      routeName(bus.route_id),
      bus.trip_id,
      bus.run_trip_id,
    ];
    if (!fields.some((field) => field.toLocaleLowerCase().includes(needle)))
      continue;
    const group = groups.get(bus.route_id);
    if (group) group.push(bus);
    else groups.set(bus.route_id, [bus]);
  }
  return (
    <>
      <QueryStatus
        query={catalog}
        source="Названия маршрутов"
        loading="Загружаем названия маршрутов…"
        failure="Названия маршрутов недоступны."
      />
      <TextInput
        type="search"
        label="Найти автобус, маршрут или рейс"
        value={search}
        onChange={(event) => setSearch(event.currentTarget.value)}
      />
      {buses.length === 0 && <Text>В прогоне пока нет автобусов.</Text>}
      {buses.length > 0 && groups.size === 0 && (
        <Text>По вашему запросу ничего не найдено.</Text>
      )}
      {selected && (
        <BusCard
          bus={selected}
          routeName={routeName(selected.route_id)}
          timezone={timezone}
          showTripState={showTripState}
          following={following}
          toggleFollowing={toggleFollowing}
        />
      )}
      {[...groups].map(([routeId, buses]) => (
        <Paper
          withBorder
          p="sm"
          component="section"
          key={routeId}
          aria-label={"Маршрут " + routeName(routeId)}
        >
          <Stack gap="xs">
            <Title order={3}>Маршрут {routeName(routeId)}</Title>
            {buses.map((bus) => (
              <Group key={bus.run_trip_id} gap="xs">
                <Button
                  variant={
                    selected?.run_trip_id === bus.run_trip_id
                      ? "light"
                      : "subtle"
                  }
                  aria-pressed={selected?.run_trip_id === bus.run_trip_id}
                  onClick={() => select(bus)}
                >
                  {bus.bus_id} · {bus.trip_id}
                </Button>
                <Badge color={bus.connection === "lost" ? "yellow" : "gray"}>
                  {connection[bus.connection]}
                </Badge>
                <Text size="sm">{speed(bus)}</Text>
                <Anchor
                  component={Link}
                  aria-label={
                    "Отчёт по рейсу " + bus.trip_id + " автобуса " + bus.bus_id
                  }
                  to={routes.reportFor(bus.run_id, bus.run_trip_id)}
                >
                  Отчёт
                </Anchor>
              </Group>
            ))}
          </Stack>
        </Paper>
      ))}
    </>
  );
}
