import { useState } from "react";
import type { LinePattern } from "@/shared/ui/map";
import {
  Alert,
  Button,
  Group,
  NativeSelect,
  Select,
  SegmentedControl,
  Stack,
  Text,
} from "@mantine/core";
import { MapLayers } from "../../ui/map-layers";
import { DirectionLayers } from "./direction-layers";
import { useRoutePlan } from "../model/use-route-plan";
import { TripSchedule } from "./trip-schedule";

export function RoutePlan() {
  const [pattern, setPattern] = useState<LinePattern>("dots");
  const {
    catalog,
    route,
    selectRoute,
    direction,
    selectDirection,
    query,
    missingDirection,
    refreshCatalog,
    plan,
    showStops,
    toggleStops,
    selectVisit,
    selection,
    mapProps,
  } = useRoutePlan();

  return (
    <Stack>
      <Group align="end">
        <Select
          label="Маршрут"
          placeholder="Выберите маршрут"
          searchable
          nothingFoundMessage="Маршрут не найден"
          disabled={!catalog.data?.length}
          data={
            catalog.data?.map((item) => ({
              value: item.route_id,
              label: item.name,
            })) ?? []
          }
          value={route?.route_id ?? null}
          onChange={selectRoute}
          allowDeselect={false}
        />
        {route && route.directions.length > 0 && (
          <NativeSelect
            label="Направление"
            value={direction?.direction_id ?? ""}
            onChange={(event) => selectDirection(event.currentTarget.value)}
            data={[
              { value: "", label: "Выберите направление", disabled: true },
              ...route.directions.map((item) => ({
                value: item.direction_id,
                label: item.from_stop_name + " → " + item.to_stop_name,
              })),
            ]}
          />
        )}
        {plan && (
          <Stack gap={4}>
            <Text size="sm" fw={500} id="route-line-pattern">
              Линия маршрута
            </Text>
            <SegmentedControl<LinePattern>
              aria-labelledby="route-line-pattern"
              value={pattern}
              onChange={setPattern}
              data={[
                { value: "dots", label: "Точки" },
                { value: "dashes", label: "Штрихи" },
              ]}
            />
          </Stack>
        )}
      </Group>
      {catalog.isPending && <Text role="status">Загружаем маршруты…</Text>}
      {catalog.data?.length === 0 && (
        <Text>В каталоге пока нет маршрутов.</Text>
      )}
      {route?.directions.length === 0 && (
        <Text>У маршрута пока нет направлений.</Text>
      )}
      {catalog.isError && (
        <Alert color="red" role="alert">
          Не удалось загрузить каталог.{" "}
          <Button variant="subtle" onClick={() => void catalog.refetch()}>
            Повторить
          </Button>
        </Alert>
      )}
      {direction && query.isPending && (
        <Text role="status">Загружаем направление…</Text>
      )}
      {direction && query.isError && (
        <Alert color="red" role="alert">
          {missingDirection
            ? "Направление больше недоступно."
            : "Не удалось загрузить направление."}{" "}
          <Button
            variant="subtle"
            onClick={
              missingDirection ? refreshCatalog : () => void query.refetch()
            }
          >
            {missingDirection ? "Обновить каталог" : "Повторить"}
          </Button>
        </Alert>
      )}
      <MapLayers {...mapProps}>
        {plan && (
          <DirectionLayers
            plan={plan}
            pattern={pattern}
            showStops={showStops}
            selection={selection}
          />
        )}
      </MapLayers>
      {plan && (
        <TripSchedule
          key={plan.id}
          plan={plan}
          refreshDirection={query.refetch}
          selectedStop={selection?.id}
          showStops={showStops}
          toggleStops={toggleStops}
          selectVisit={selectVisit}
        />
      )}
    </Stack>
  );
}
