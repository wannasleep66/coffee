import { Disclosure } from "@/shared/ui/disclosure";
import { Chevron } from "@/shared/ui/chevron";
import { useState } from "react";
import {
  Alert,
  Button,
  Checkbox,
  SegmentedControl,
  Skeleton,
  Stack,
} from "@mantine/core";
import type { Point } from "geojson";
import { Popup } from "react-map-gl/maplibre";
import { QueryStatus } from "@/shared/ui/query-status";
import type { LinePattern } from "@/shared/ui/map";
import type { MapLayerProps } from "../../model/map-layers";
import { MapLayers } from "../../ui/map-layers";
import type { DirectionPlan } from "../domain/direction-plan";
import { useTripSchedule } from "../model/use-trip-schedule";
import { DirectionLayers } from "./direction-layers";
import classes from "./route-plan.module.css";

type TripScheduleProps = {
  plan: DirectionPlan;
  refreshDirection: () => Promise<unknown>;
  selection: { id: string | number; geometry: Point } | null;
  mapProps: MapLayerProps;
  showStops: boolean;
  toggleStops: () => void;
  selectVisit: (id: string) => void;
  closeStop: () => void;
};

export function TripSchedule({
  plan,
  refreshDirection,
  selection,
  mapProps,
  showStops,
  toggleStops,
  selectVisit,
  closeStop,
}: TripScheduleProps) {
  const [pattern, setPattern] = useState<LinePattern | "solid">("solid");
  const { trip, selectTrip, times, query, missing, mismatch, refresh } =
    useTripSchedule(plan, refreshDirection);
  const visits = plan.visits.map((visit, index) => ({
    ...visit,
    number: index + 1,
    time: times?.get(visit.id),
  }));
  const selectedVisits = visits.filter(
    (visit) => visit.stopId === selection?.id,
  );
  return (
    <>
      <h2>Рейсы по отправлению</h2>
      {plan.trips.length ? (
        <div
          role="group"
          aria-label="Рейсы по отправлению"
          className={[classes.Choices, classes.Departures].join(" ")}
        >
          {plan.trips.map((item) => (
            <button
              type="button"
              key={item.id}
              aria-pressed={item.id === trip?.id}
              onClick={() => selectTrip(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
      ) : (
        <p>У направления нет рейсов.</p>
      )}
      {trip && (
        <QueryStatus
          query={query}
          source="Расписание"
          failure={
            missing
              ? "Рейс больше недоступен."
              : "Не удалось загрузить расписание."
          }
          retry={refresh}
          retryLabel={
            missing ? "Обновить список рейсов" : "Обновить расписание"
          }
        />
      )}
      {mismatch && (
        <Alert color="orange" role="alert">
          Версии расписания и направления расходятся.
          <Button variant="subtle" onClick={refresh}>
            Обновить расписание
          </Button>
        </Alert>
      )}
      <h2>Посещения по порядку</h2>
      <ol className={classes.Visits} aria-busy={query.isLoading}>
        {visits.map((visit) => (
          <li key={visit.id}>
            <button
              type="button"
              className={classes.Row}
              aria-pressed={selection?.id === visit.stopId}
              onClick={() => selectVisit(visit.stopId)}
            >
              <span>
                <strong>
                  {visit.number}. {visit.name}
                </strong>
                {trip && query.isLoading ? (
                  <Skeleton
                    component="span"
                    display="block"
                    aria-hidden="true"
                    width={110}
                    mt={2}
                    height={17}
                  />
                ) : (
                  visit.time && <small>{visit.time}</small>
                )}
              </span>
              {selection?.id === visit.stopId && <Chevron direction="right" />}
            </button>
          </li>
        ))}
      </ol>
      <MapLayers {...mapProps}>
        <DirectionLayers
          plan={plan}
          pattern={pattern}
          showStops={showStops}
          selection={selection}
        />
        {selection && selectedVisits.length > 0 && (
          <Popup
            longitude={selection.geometry.coordinates[0]}
            latitude={selection.geometry.coordinates[1]}
            offset={16}
            maxWidth="min(265px, 80vw)"
            className={classes.Popup}
            closeButton={false}
            closeOnClick={false}
            focusAfterOpen={false}
          >
            <section
              aria-label={"Посещения остановки " + selectedVisits[0].name}
              className={classes.StopCard}
            >
              <h2>{selectedVisits[0].name}</h2>
              {selectedVisits.map((visit) => (
                <p key={visit.id}>
                  Посещение {visit.number}
                  {visit.time && " · " + visit.time}
                </p>
              ))}
              <footer className={classes.CardActions}>
                {trip && <small>Рейс {trip.id}</small>}
                <Button
                  variant="default"
                  className={classes.Back}
                  onClick={closeStop}
                >
                  Закрыть
                </Button>
              </footer>
            </section>
          </Popup>
        )}
      </MapLayers>
      <Disclosure label="Отображение на карте">
        <Stack gap="xs" align="flex-start">
          <Checkbox
            label="Показать остановки"
            checked={showStops}
            onChange={toggleStops}
          />
          <SegmentedControl<LinePattern | "solid">
            aria-label="Линия маршрута"
            size="xs"
            value={pattern}
            onChange={setPattern}
            data={[
              { value: "solid", label: "Линия" },
              { value: "dots", label: "Точки" },
              { value: "dashes", label: "Штрихи" },
            ]}
          />
        </Stack>
      </Disclosure>
    </>
  );
}
