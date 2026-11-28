import { Chevron } from "@/shared/ui/chevron";
import { SearchInput } from "@/shared/ui/search-input";
import { UnstyledButton } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useQueries } from "@tanstack/react-query";
import type { FeatureCollection, LineString } from "geojson";
import { GeoJsonLayer } from "@/shared/ui/map";
import { MapLayers } from "../../ui/map-layers";
import { useMapColors } from "../../model/use-map-colors";
import type { MethodResponse } from "openapi-fetch";
import { rqClient, type fetchClient } from "@/shared/api/instance";
import { QueryStatus } from "@/shared/ui/query-status";
import classes from "./route-plan.module.css";

type Routes = MethodResponse<typeof fetchClient, "get", "/api/routes">;

const catalogLayer = "catalog-routes";

function terminals(route: Routes[number]) {
  const [first, second] = route.directions;
  if (
    route.directions.length === 2 &&
    first.from_stop_name !== first.to_stop_name &&
    first.from_stop_name === second.to_stop_name &&
    first.to_stop_name === second.from_stop_name
  )
    return first.from_stop_name + " ↔ " + first.to_stop_name;
  return [
    ...new Set(
      route.directions.map(({ from_stop_name, to_stop_name }) =>
        from_stop_name === to_stop_name
          ? from_stop_name + " · кольцевой"
          : from_stop_name + " → " + to_stop_name,
      ),
    ),
  ].join(" / ");
}

export function RouteCatalog({
  routes,
  search,
  setSearch,
  open,
}: {
  routes: Routes;
  search: string;
  setSearch: (value: string) => void;
  open: (id: string, directionId?: string) => void;
}) {
  const colors = useMapColors();
  const [needle] = useDebouncedValue(
    search.trim().toLocaleLowerCase("ru"),
    150,
  );
  const directMatch = (route: Routes[number]) =>
    ("Маршрут " + route.name + " " + terminals(route))
      .toLocaleLowerCase("ru")
      .includes(needle);
  const directions = routes.flatMap((route) => route.directions);
  const reads = useQueries({
    queries: directions.map((d) =>
      rqClient.queryOptions(
        "get",
        "/api/directions/{direction_id}",
        { params: { path: { direction_id: d.direction_id } } },
        { staleTime: 60000 },
      ),
    ),
  });
  const matches = new Set(
    reads.flatMap(({ data }) =>
      data?.stops.some((stop) =>
        stop.name.toLocaleLowerCase("ru").includes(needle),
      )
        ? [data.route_id]
        : [],
    ),
  );
  const filtered = routes.filter(
    (route) => directMatch(route) || matches.has(route.route_id),
  );
  const routeIds = new Set(filtered.map((route) => route.route_id));
  const lines: FeatureCollection<LineString> = {
    type: "FeatureCollection",
    features: reads.flatMap(({ data }) =>
      data && routeIds.has(data.route_id)
        ? [
            {
              type: "Feature",
              geometry: data.geometry,
              properties: {
                routeId: data.route_id,
                directionId: data.direction_id,
              },
            },
          ]
        : [],
    ),
  };
  return (
    <>
      <MapLayers
        interactiveLayerIds={[catalogLayer]}
        onClick={(event) => {
          const props = event.features?.[0]?.properties;
          if (
            typeof props?.routeId === "string" &&
            typeof props.directionId === "string"
          )
            open(props.routeId, props.directionId);
        }}
      >
        <GeoJsonLayer
          id={catalogLayer}
          type="line"
          data={lines}
          layout={{ "line-cap": "round", "line-join": "round" }}
          paint={{ "line-color": colors.timetable, "line-width": 5.2 }}
        />
      </MapLayers>
      <SearchInput
        aria-label="Поиск по номеру или остановке"
        placeholder="Поиск по номеру или остановке"
        value={search}
        onChange={(event) => setSearch(event.currentTarget.value)}
        classNames={{ input: classes.Search }}
      />
      <h2>Подготовленные маршруты</h2>
      {filtered.map((route) => (
        <UnstyledButton
          className={classes.Row}
          key={route.route_id}
          onClick={() => open(route.route_id)}
        >
          <span>
            <strong>Маршрут {route.name}</strong>
            <small>{terminals(route)}</small>
          </span>
          <Chevron direction="right" />
        </UnstyledButton>
      ))}
      {reads.map(
        (query, i) =>
          !query.data && (
            <QueryStatus
              key={directions[i].direction_id}
              query={query}
              source={
                directions[i].from_stop_name +
                " → " +
                directions[i].to_stop_name
              }
              loading="Загружаем трассу и остановки…"
              failure="Не удалось загрузить трассу и остановки направления."
            />
          ),
      )}
      {!filtered.length && reads.every((read) => read.data) && (
        <p>
          {routes.length
            ? "Маршруты не найдены."
            : "В каталоге пока нет маршрутов."}
        </p>
      )}
    </>
  );
}
