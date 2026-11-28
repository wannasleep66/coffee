import { Anchor, Group, Stack, Title } from "@mantine/core";
import { NavLink, Outlet } from "react-router-dom";
import { MapWidget } from "./ui/map-widget";
import { routes } from "@/shared/model/routes";
import classes from "./map.module.css";

export function Component() {
  return (
    <MapWidget>
      <header className={classes.Navigation}>
        <Group justify="space-between">
          <Title order={1} size="h3">
            coffee
          </Title>
          <Anchor href="/docs" size="xs">
            Документация API
          </Anchor>
        </Group>
        <nav aria-label="Режим карты">
          <NavLink to={routes.plan} end>
            План маршрута
          </NavLink>
          <NavLink to={routes.live}>Автобусы в эфире</NavLink>
          <NavLink to={routes.runControl} end>
            Управление прогонами
          </NavLink>
          <NavLink to={routes.archive}>Архив прогонов</NavLink>
          <NavLink to={routes.analytics}>Аналитика</NavLink>
        </nav>
      </header>
      <Stack p="md">
        <Outlet />
      </Stack>
    </MapWidget>
  );
}
