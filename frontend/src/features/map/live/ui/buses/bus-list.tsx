import { SearchInput } from "@/shared/ui/search-input";
import { useState } from "react";
import { Button, SegmentedControl, Select } from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import type { Bus } from "../../domain/live-run";
import type { RunSchemas } from "@/shared/api/schema";
import { connection } from "./bus-labels";
import { rightIcon } from "../assets";
import classes from "../../live-traffic.module.css";

export function BusList({
  buses,
  plans,
  names,
  routeId,
  busFilter,
  filterRoute,
  filterBus,
  select,
  selectStop,
  searching,
  setSearching,
  eventTrips,
}: {
  buses: Bus[];
  plans: RunSchemas["PlanSnapshot"][];
  names: Map<string, string>;
  routeId: string | null;
  busFilter: string | null;
  filterRoute: (id: string | null) => void;
  filterBus: (id: string | null) => void;
  select: (bus: Bus) => void;
  selectStop: (id: string) => void;
  searching: boolean;
  setSearching: (value: boolean) => void;
  eventTrips: Set<string>;
}) {
  const [section, setSection] = useState("buses");
  const [query, setQuery] = useState("");
  const needle = query.trim().toLocaleLowerCase("ru");
  const match = (...values: string[]) =>
    values.some((value) => value.toLocaleLowerCase("ru").includes(needle));
  const routeName = (id: string) => names.get(id) ?? id;
  const routeIds = [...new Set(buses.map((bus) => bus.route_id))];
  const routeBuses = buses.filter(
    (bus) => !routeId || bus.route_id === routeId,
  );
  const routePlans = plans.filter((plan) => plan.route_id === routeId);
  const showStops = !searching && !!routeId && section === "stops";
  const endpoints = (id: string) => {
    const plan = plans.find((p) => p.route_id === id);
    const first = plan?.visits[0],
      last = plan?.visits.at(-1);
    if (!first || !last) return "";
    return first.stop_id === last.stop_id
      ? first.stop_name + " · кольцевой"
      : first.stop_name + " → " + last.stop_name;
  };
  const matchingRoutes = routeIds.filter((id) =>
    match("Маршрут " + routeName(id), id, endpoints(id)),
  );
  const matchingBuses = searching
    ? buses.filter((bus) =>
        match(
          bus.bus_id,
          bus.run_trip_id,
          bus.trip_id,
          routeName(bus.route_id),
        ),
      )
    : routeBuses.filter((bus) => !busFilter || bus.run_trip_id === busFilter);
  const stops = new Map<string, { name: string; routes: Set<string> }>();
  for (const plan of plans)
    for (const stop of plan.stops) {
      const entry = stops.get(stop.stop_id) ?? {
        name: stop.name,
        routes: new Set<string>(),
      };
      entry.routes.add(plan.route_id);
      stops.set(stop.stop_id, entry);
    }
  const matchingStops = [...stops].filter(([id, stop]) =>
    match(stop.name, id, ...[...stop.routes].map(routeName)),
  );
  function finish(action: () => void) {
    setQuery("");
    setSearching(false);
    action();
  }
  function row(
    label: string,
    detail: string,
    action: () => void,
    tone?: string,
  ) {
    return (
      <button type="button" className={classes.Row} onClick={action}>
        {tone && <i data-tone={tone} />}
        <span>
          <strong>{label}</strong>
          <small>{detail}</small>
        </span>
        <img alt="" src={rightIcon} />
      </button>
    );
  }
  return (
    <>
      <SearchInput
        aria-label="Поиск на карте"
        placeholder="Поиск автобуса или остановки"
        value={searching ? query : ""}
        onFocus={() => setSearching(true)}
        onChange={(event) => setQuery(event.currentTarget.value)}
        classNames={{ input: classes.Search }}
      />
      {searching ? (
        <>
          <h2>Маршруты · {matchingRoutes.length}</h2>
          {matchingRoutes.map((id) => (
            <div key={id}>
              {row(
                "Маршрут " + routeName(id),
                (endpoints(id) ? endpoints(id) + " · " : "") +
                  "Автобусов на маршруте · " +
                  buses.filter((bus) => bus.route_id === id).length,
                () => finish(() => filterRoute(id)),
              )}
            </div>
          ))}
        </>
      ) : (
        <div className={classes.Filters}>
          <Select
            searchable
            clearable
            aria-label="Фильтр маршрута"
            value={routeId}
            placeholder="Все маршруты"
            onChange={filterRoute}
            data={routeIds.map((id) => ({
              value: id,
              label: "Маршрут " + routeName(id),
            }))}
          />
          <Select
            searchable
            clearable
            aria-label="Фильтр автобуса"
            value={busFilter}
            placeholder="Все автобусы"
            onChange={filterBus}
            data={routeBuses.map((bus) => ({
              value: bus.run_trip_id,
              label: bus.bus_id + " · " + bus.trip_id,
            }))}
          />
        </div>
      )}
      {!searching && routeId && (
        <SegmentedControl
          fullWidth
          size="sm"
          aria-label="Список маршрута"
          value={section}
          onChange={setSection}
          data={[
            { value: "buses", label: "Автобусы · " + routeBuses.length },
            { value: "stops", label: "Остановки" },
          ]}
        />
      )}
      {showStops &&
        routePlans.map((plan) => (
          <section key={JSON.stringify([plan.direction_id, plan.plan_version])}>
            <h2>
              {plan.visits[0]?.stop_name} → {plan.visits.at(-1)?.stop_name}
            </h2>
            <ol className={classes.VisitList}>
              {plan.visits.map((visit) => (
                <li key={visit.visit_id}>
                  <button
                    type="button"
                    onClick={() => selectStop(visit.stop_id)}
                  >
                    {visit.stop_name}
                  </button>
                </li>
              ))}
            </ol>
          </section>
        ))}
      {!showStops && (
        <>
          <h2>
            {searching
              ? "Автобусы · " + matchingBuses.length
              : routeId
                ? "Маршрут " + routeName(routeId)
                : "На карте"}
          </h2>
          {matchingBuses.map((bus) => {
            const deviation = eventTrips.has(bus.run_trip_id);
            const label = deviation
              ? "Сход с трассы"
              : connection[bus.connection];
            return (
              <div key={bus.run_trip_id}>
                {row(
                  "Автобус " + bus.bus_id,
                  label + " · маршрут " + routeName(bus.route_id),
                  () => finish(() => select(bus)),
                  deviation
                    ? "deviation"
                    : bus.connection === "lost"
                      ? "gap"
                      : "normal",
                )}
                {!searching && routeId && (
                  <Button
                    component={Link}
                    to={routes.reportFor(bus.run_id, bus.run_trip_id)}
                    variant="subtle"
                    size="compact-xs"
                  >
                    Отчёт по рейсу {bus.trip_id}
                  </Button>
                )}
              </div>
            );
          })}
          {!searching && !matchingBuses.length && (
            <p>Автобусов на карте пока нет.</p>
          )}
        </>
      )}
      {searching && (
        <>
          <h2>Остановки · {matchingStops.length}</h2>
          {matchingStops.map(([id, stop]) => (
            <div key={id}>
              {row(
                stop.name,
                "На маршруте " + [...stop.routes].map(routeName).join(", "),
                () => finish(() => selectStop(id)),
              )}
            </div>
          ))}
          {!matchingBuses.length &&
            !matchingRoutes.length &&
            !matchingStops.length && (
              <p>По вашему запросу ничего не найдено.</p>
            )}
        </>
      )}
    </>
  );
}
