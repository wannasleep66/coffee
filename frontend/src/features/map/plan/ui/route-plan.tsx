import { SearchInput } from "@/shared/ui/search-input";
import { Button } from "@mantine/core";
import { type ReactNode, useState } from "react";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { useRoutePlan } from "../model/use-route-plan";
import { RouteImport } from "./route-import";
import { RouteCatalog } from "./route-catalog";
import { TripSchedule } from "./trip-schedule";
import classes from "./route-plan.module.css";

export function RoutePlan({
  panelToggle,
  expand,
}: {
  panelToggle: ReactNode;
  expand: () => void;
}) {
  const [search, setSearch] = useState("");
  const state = useRoutePlan();
  const { catalog, route, direction, query, plan } = state;
  return (
    <section
      className={classes.RoutePlan}
      data-centered-point={Boolean(state.selection) || undefined}
      data-direction-card={route ? true : undefined}
    >
      <header className={classes.Header}>
        <div>
          <h1>{route ? "Маршрут " + route.name : "План маршрутов"}</h1>
          <p>
            {route
              ? ["Расписание", plan?.timezoneLabel].filter(Boolean).join(" · ")
              : "Расписание до запуска симуляции"}
          </p>
        </div>
        {route ? (
          <Button
            variant="default"
            className={classes.Back}
            onClick={() => state.selectRoute(null)}
          >
            Назад
          </Button>
        ) : (
          panelToggle
        )}
      </header>
      {!route && (
        <>
          <RouteImport onImported={() => setSearch("")} />
          <SearchInput
            aria-label="Поиск по номеру или остановке"
            placeholder="Поиск по номеру или остановке"
            value={search}
            onChange={(event) => setSearch(event.currentTarget.value)}
            classNames={{ input: classes.Search }}
          />
          <h2>Подготовленные маршруты</h2>
        </>
      )}
      <QueryStatus
        query={catalog}
        source="Каталог маршрутов"
        loading="Загружаем маршруты…"
        skeleton={<SkeletonRows />}
        failure="Не удалось загрузить каталог."
      />
      {!route && catalog.data && (
        <RouteCatalog
          routes={catalog.data}
          search={search}
          open={(id, directionId) => {
            state.selectRoute(id, directionId);
            expand();
          }}
        />
      )}
      {route && (
        <>
          <h2>Направление</h2>
          {!route.directions.length ? (
            <p>У маршрута пока нет направлений.</p>
          ) : route.directions.length === 1 ? (
            <strong>
              {route.directions[0].from_stop_name} →{" "}
              {route.directions[0].to_stop_name}
            </strong>
          ) : (
            <div
              role="group"
              aria-label="Направление"
              className={classes.Choices}
            >
              {route.directions.map((d) => (
                <button
                  type="button"
                  key={d.direction_id}
                  aria-pressed={direction?.direction_id === d.direction_id}
                  onClick={() => {
                    if (direction?.direction_id !== d.direction_id)
                      state.selectDirection(d.direction_id);
                  }}
                >
                  {d.from_stop_name} → {d.to_stop_name}
                </button>
              ))}
            </div>
          )}
          {direction && (
            <QueryStatus
              query={query}
              source="Направление"
              loading="Загружаем направление…"
              skeleton={<SkeletonRows height={40} />}
              failure={
                state.missingDirection
                  ? "Направление больше недоступно."
                  : "Не удалось загрузить направление."
              }
              retry={
                state.missingDirection ? state.refreshCatalog : query.refetch
              }
              retryLabel={
                state.missingDirection ? "Обновить каталог" : "Повторить"
              }
            />
          )}
          {plan && (
            <TripSchedule
              key={plan.id}
              plan={plan}
              refreshDirection={query.refetch}
              selection={state.selection}
              mapProps={state.mapProps}
              showStops={state.showStops}
              toggleStops={state.toggleStops}
              selectVisit={state.selectVisit}
              closeStop={state.closeStop}
            />
          )}
        </>
      )}
    </section>
  );
}
