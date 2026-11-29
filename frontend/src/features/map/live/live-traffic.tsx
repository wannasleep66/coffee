import { useEffect, useMemo, useRef, useState } from "react";
import { Alert, Button } from "@mantine/core";
import { Link, useOutletContext } from "react-router-dom";
import { QueryStatus, SkeletonRows } from "@/shared/ui/query-status";
import { rqClient } from "@/shared/api/instance";
import { routes, type MapLink } from "@/shared/model/routes";
import { Focusable, Followable } from "@/shared/ui/map";
import { MapLayers } from "../ui/map-layers";
import { BusList, BusCard } from "./ui/buses";
import { useDetectedEvents } from "./model/use-detected-events";
import { eventNames } from "./domain/event-names";
import { type Bus, type LiveRun } from "./domain/live-run";
import { mapPlans, useLivePlans } from "./model/use-live-plans";
import { usePlayback } from "./model/use-playback";
import { Timeline } from "./ui/timeline";
import { StopVisits } from "./ui/stop-visits";
import { busLayer, stopLayer, LiveLayers } from "./ui/live-layers";
import {
  EventCard,
  EventList,
  MapMarkers,
  VisitEventMarkers,
  type EventSelection,
} from "./ui/events";
import classes from "./live-traffic.module.css";
import { routePickLayers } from "./domain/map-features";

const interactiveLayers = [
  ...routePickLayers,
  busLayer,
  stopLayer,
  "live-deviation-boundaries",
  "live-deviations",
  "live-gps-gaps",
  "live-uncertain-tracks",
];

export function LiveTraffic({
  runId,
  run: recording,
  liveOnly,
  link,
}: {
  runId: string;
  run: LiveRun;
  link: MapLink;
  liveOnly: boolean;
}) {
  const { expand } = useOutletContext<{
    expand: () => void;
  }>();
  const playback = usePlayback(recording, link);
  const run = playback.frame;
  const [routeId, setRouteId] = useState<string | null>(null);
  const [busFilter, setBusFilter] = useState<string | null>(null);
  const [requestedTripId, setRequestedTripId] = useState(link.tripId);
  const [selectedBusId, setSelectedBusId] = useState<string | null>(null);
  const [stopSelection, setStopSelection] = useState<{ id: string } | null>(
    null,
  );
  const stopId = stopSelection?.id ?? null;
  const [event, setEvent] = useState<EventSelection | null>(() => {
    if (link.eventId) return { kind: "event", id: link.eventId };
    if (!link.focusGap || link.at === null) return null;
    const at = link.at;
    const interval = playback.gaps
      .find((row) => row.bus.run_trip_id === link.tripId)
      ?.intervals.find((gap) => gap.from <= at && at <= gap.to);
    return interval ? { kind: "gap", interval } : null;
  });
  const [searching, setSearching] = useState(false);
  const [following, setFollowing] = useState(Boolean(link.tripId && !event));
  const [fitRoutes, setFitRoutes] = useState(!link.tripId);
  const { plans, reads } = useLivePlans(runId, recording.buses);
  const catalog = rqClient.useQuery("get", "/api/routes");
  const names = new Map(
    catalog.data?.map((route) => [route.route_id, route.name]),
  );
  const currentByBus = useMemo(() => {
    const byBus = new Map<string, Bus>();
    for (const bus of run.buses) {
      if (run === recording || bus.last_point || !byBus.has(bus.bus_id))
        byBus.set(bus.bus_id, bus);
    }
    return byBus;
  }, [run, recording]);
  const requested = run.buses.find(
    (bus) => bus.run_trip_id === requestedTripId,
  );
  const selected = selectedBusId
    ? currentByBus.get(selectedBusId)
    : requested && playback.live && !event
      ? currentByBus.get(requested.bus_id)
      : requested;
  const selectedId = selected?.run_trip_id ?? requestedTripId;
  const busesOnMap = useMemo(() => {
    const buses = new Map(currentByBus);
    if (selected) buses.set(selected.bus_id, selected);
    return [...buses.values()];
  }, [currentByBus, selected]);
  const filter = busFilter ? currentByBus.get(busFilter) : undefined;
  const filterDirection = filter?.direction_id;
  const filterVersion = filter?.plan_version;
  const layout = useMemo(
    () =>
      mapPlans(
        plans.filter(
          (plan) =>
            (!routeId || plan.route_id === routeId) &&
            (!filterDirection ||
              (filterDirection === plan.direction_id &&
                filterVersion === plan.plan_version)),
        ),
      ),
    [plans, routeId, filterDirection, filterVersion],
  );
  const timezone =
    plans.find(
      (p) =>
        p.direction_id === selected?.direction_id &&
        p.plan_version === selected.plan_version,
    )?.timezone ?? layout.plans[0]?.timezone;
  const stop = layout.stops.find((s) => s.stop_id === stopId);
  const visible = useMemo(() => {
    const buses = busesOnMap.filter(
      (bus) =>
        (!routeId || bus.route_id === routeId) &&
        (!busFilter || bus.bus_id === busFilter),
    );
    const ids = new Set(buses.map((bus) => bus.run_trip_id));
    return {
      ...run,
      buses,
      tracks: new Map([...run.tracks].filter(([id]) => ids.has(id))),
    };
  }, [run, routeId, busFilter, busesOnMap]);
  // An explicitly opened archived event describes the full detector result, including its return.
  const eventSource = recording.state === "running" ? run : recording;
  const tripTrack = selectedId ? eventSource.tracks.get(selectedId) : undefined;
  const episode =
    event?.kind === "event" ? tripTrack?.episodes.get(event.id) : undefined;
  const archiveReplay =
    link.replay && !link.tripId && recording.state !== "running";
  const detectedId = event?.kind === "event" && !episode ? event.id : null;
  const detected = useDetectedEvents(runId, {
    refetchInterval: recording.state === "running" ? 15000 : false,
  });
  const previousRunState = useRef(recording.state);
  const { refetch: refreshEvents } = detected;
  useEffect(() => {
    if (previousRunState.current === "running" && recording.state !== "running")
      void refreshEvents();
    previousRunState.current = recording.state;
  }, [recording.state, refreshEvents]);
  const visitEvents = (detected.data ?? []).filter(
    (e) =>
      (e.kind === "early" || e.kind === "late" || e.kind === "missed_stop") &&
      (playback.live || Date.parse(e.started_at) <= playback.at) &&
      (!routeId || e.route_id === routeId) &&
      (!busFilter || e.bus_id === busFilter),
  );
  const selectedEvent = detected.data?.find(
    (e) =>
      e.event_id === detectedId &&
      e.run_trip_id === selectedId &&
      e.run_id === runId,
  );
  const gap =
    event?.kind === "gap"
      ? (playback.gaps
          .find((row) => row.bus.run_trip_id === selectedId)
          ?.intervals.find(
            (item) =>
              item.from <= event.interval.from &&
              item.to >= event.interval.from,
          ) ?? event.interval)
      : selectedEvent && selectedEvent.kind === "gps_gap"
        ? {
            from: Date.parse(selectedEvent.started_at),
            to: Date.parse(selectedEvent.ended_at ?? recording.at),
          }
        : undefined;
  const gapPoint =
    gap &&
    tripTrack?.points.findLast((p) => Date.parse(p.observed_at) <= gap.from);
  const eventPlan = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/plan",
    { params: { path: { run_id: runId, run_trip_id: selectedId ?? "" } } },
    { enabled: Boolean(selectedEvent?.visit_id), staleTime: Infinity },
  );
  const visit = eventPlan.data?.visits.find(
    (v) => v.visit_id === selectedEvent?.visit_id,
  );
  const eventCoordinates = selectedEvent?.coordinates ?? visit?.coordinates;
  const locationLabel = gap
    ? "Последняя позиция до потери GPS"
    : selectedEvent && eventNames[selectedEvent.kind];
  const startLng =
    episode?.exit_coordinates[0] ??
    eventCoordinates?.[0] ??
    gapPoint?.coordinates[0];
  const startLat =
    episode?.exit_coordinates[1] ??
    eventCoordinates?.[1] ??
    gapPoint?.coordinates[1];
  const endLng = episode?.return_coordinates?.[0];
  const endLat = episode?.return_coordinates?.[1];
  const eventTarget = useEventTarget(startLng, startLat, endLng, endLat);
  const currentPlan =
    selected &&
    layout.plans.find(
      (p) =>
        p.direction_id === selected.direction_id &&
        p.plan_version === selected.plan_version,
    );
  const target =
    eventTarget ??
    (stop
      ? layout.markers.features.find((f) => f.properties?.id === stopId)
      : selected && following && !selected.last_point
        ? currentPlan
        : fitRoutes
          ? layout
          : null);
  function clear() {
    setEvent(null);
    setSelectedBusId(null);
    setRequestedTripId(null);
    setStopSelection(null);
    setFollowing(false);
    setSearching(false);
  }
  function selectRoute(id: string | null) {
    clear();
    expand();
    setRouteId(id);
    setBusFilter(null);
    setFitRoutes(true);
  }
  function selectBus(bus: Bus) {
    clear();
    expand();
    setFitRoutes(false);
    setSelectedBusId(bus.bus_id);
    setFollowing(true);
    if (routeId && bus.route_id !== routeId) setRouteId(null);
    if (busFilter && bus.bus_id !== busFilter) setBusFilter(null);
  }
  function selectStop(id: string, fromSearch = false) {
    clear();
    expand();
    if (fromSearch) {
      setRouteId(null);
      setBusFilter(null);
    }
    setStopSelection({ id });
    setFitRoutes(false);
  }
  function selectEvent(id: string, next: EventSelection) {
    clear();
    expand();
    setRequestedTripId(id);
    setEvent(next);
    setFitRoutes(false);
  }
  function goBack() {
    if (event) {
      setEvent(null);
      return;
    }
    clear();
  }
  const events = visible.buses.flatMap((bus) =>
    [...(eventSource.tracks.get(bus.run_trip_id)?.episodes.values() ?? [])].map(
      (value) => ({ bus, value }),
    ),
  );
  const gaps = playback.gaps.filter((row) =>
    visible.buses.some((bus) => bus.run_trip_id === row.bus.run_trip_id),
  );
  const detail = Boolean(selected || searching || event);
  const title = searching
    ? "Поиск на карте"
    : episode
      ? "Сход с трассы"
      : gap
        ? "Потеря GPS"
        : selectedEvent
          ? eventNames[selectedEvent.kind]
          : archiveReplay && !selected
            ? "Запись прогона " + runId.slice(0, 8)
            : selected
              ? "Автобус " + selected.bus_id
              : liveOnly
                ? null
                : "Сводка";
  const subtitle = searching
    ? "Маршруты, автобусы и остановки"
    : selected
      ? "Рейс " + selected.trip_id
      : playback.live
        ? null
        : "Запись прогона";
  return (
    <section
      className={classes.LiveTraffic}
      data-centered-point={
        Boolean(
          stop ||
          (following && selected?.last_point) ||
          eventTarget?.geometry.type === "Point",
        ) || undefined
      }
    >
      {(title || subtitle || detail) && (
        <header>
          <div>
            {title && <h2>{title}</h2>}
            {subtitle && <small>{subtitle}</small>}
          </div>
          {(searching || event) && (
            <Button variant="default" size="xs" onClick={goBack}>
              Назад
            </Button>
          )}
        </header>
      )}
      {selectedId && !selected && (
        <Alert color="yellow">
          В этом прогоне нет выполнения рейса {selectedId}.
        </Alert>
      )}
      {link.at !== null &&
        playback.available &&
        (link.at < playback.start || link.at > playback.end) && (
          <Alert color="yellow">
            Момент из ссылки находится за пределами доступной записи.
          </Alert>
        )}
      {archiveReplay && !detail && (
        <>
          <strong>{playback.playing ? "Воспроизведение" : "На паузе"}</strong>
          {playback.available && (
            <small>
              Начало доступной записи ·{" "}
              {new Date(playback.start).toLocaleTimeString("ru-RU", {
                timeZone: timezone,
              })}
            </small>
          )}
          <h2>Эпизоды</h2>
          <QueryStatus
            query={detected}
            source="Эпизоды"
            loading="Загружаем эпизоды…"
            skeleton={<SkeletonRows count={2} height={28} />}
            failure="Не удалось загрузить эпизоды."
          />
          {detected.data?.length === 0 && (
            <small>Обнаруженных событий нет.</small>
          )}
          {detected.data?.map((e) => (
            <Link
              className={classes.Row}
              key={e.run_trip_id + "/" + e.event_id}
              to={routes.eventOnMap(runId, e.run_trip_id, e)}
            >
              <span>
                <strong>
                  {new Date(e.started_at).toLocaleTimeString("ru-RU", {
                    timeZone: timezone,
                  })}{" "}
                  · {eventNames[e.kind]}
                </strong>
                <small>
                  Автобус {e.bus_id} · рейс {e.trip_id}
                </small>
              </span>
            </Link>
          ))}
        </>
      )}
      {!liveOnly && !archiveReplay && !detail && (
        <nav className={classes.Modes} aria-label="Режим карты">
          {recording.state === "running" && (
            <button aria-pressed={playback.live} onClick={playback.goLive}>
              Эфир
            </button>
          )}
          <Link to={routes.plan}>План</Link>
          <button
            aria-pressed={!playback.live}
            disabled={!playback.available}
            onClick={() => playback.seek(playback.at)}
          >
            Запись
          </button>
        </nav>
      )}
      <MapLayers
        interactiveLayerIds={interactiveLayers}
        onClick={(e) => {
          const hit = e.features?.[0];
          if (!hit) return;
          const props = hit.properties;
          if (hit.layer.id === busLayer) {
            const bus = run.buses.find((b) => b.run_trip_id === hit.id);
            if (bus) selectBus(bus);
          } else if (hit.layer.id === stopLayer && typeof hit.id === "string")
            selectStop(hit.id);
          else if (
            routePickLayers.includes(hit.layer.id) &&
            typeof props.routeId === "string"
          )
            selectRoute(props.routeId);
          else if (typeof props.runTripId === "string") {
            if (typeof props.eventId === "string")
              selectEvent(props.runTripId, {
                kind: "event",
                id: props.eventId,
              });
            else if (Number.isFinite(props.from))
              selectEvent(props.runTripId, {
                kind: "gap",
                interval: { from: props.from, to: props.to },
              });
          }
        }}
      >
        <Focusable target={target ?? null} pointSelection={stopSelection}>
          <LiveLayers
            run={visible}
            selectedId={selectedId}
            eventId={episode?.event_id ?? null}
            plans={plans}
            selectRoute={selectRoute}
            routeNames={names}
            visiblePlans={layout.plans}
            activeRoute={routeId ?? selected?.route_id ?? filter?.route_id}
            stops={layout.markers}
            stopId={stopId}
            selectedGap={gap}
            archivedTrack={
              (episode || gap) && eventSource !== run ? tripTrack : undefined
            }
          />
        </Focusable>
        <MapMarkers
          tracks={visible.tracks}
          buses={visible.buses}
          stops={layout.stops}
          selectedBus={selectedId}
          selectedStop={stopId}
          selectBus={selectBus}
          selectStop={selectStop}
          episode={episode}
          eventLocation={
            !episode && startLng != null && startLat != null && locationLabel
              ? {
                  longitude: startLng,
                  latitude: startLat,
                  label: locationLabel,
                }
              : undefined
          }
          timezone={timezone}
        />
        {!event && (
          <VisitEventMarkers
            events={visitEvents}
            selectedId={selectedId}
            timezone={timezone}
            select={(tripId, id) => selectEvent(tripId, { kind: "event", id })}
          />
        )}
        {selected && following && (
          <Followable
            key={selected.run_trip_id}
            coordinates={
              selected.last_point
                ? [
                    selected.last_point.coordinates[0],
                    selected.last_point.coordinates[1],
                  ]
                : null
            }
            minZoom={15}
            onInterrupt={() => setFollowing(false)}
          />
        )}
      </MapLayers>
      {stop && (
        <StopVisits
          runId={runId}
          stop={stop}
          running={recording.state === "running"}
          close={() => setStopSelection(null)}
          selectBus={(id) => {
            const bus = run.buses.find((b) => b.run_trip_id === id);
            if (bus) selectBus(bus);
          }}
        />
      )}
      {(detectedId || (!archiveReplay && !event && !searching)) && (
        <QueryStatus
          query={detected}
          source="Обнаруженные события"
          loading="Загружаем события…"
          failure="Не удалось загрузить события."
        />
      )}
      {detectedId && detected.isSuccess && !selectedEvent && (
        <Alert color="yellow">Событие отсутствует в записи рейса.</Alert>
      )}
      {selectedEvent && !gap && (
        <section className={classes.Event} aria-label="Карточка события">
          {visit && <strong>Остановка «{visit.stop_name}»</strong>}
          <small>
            Автобус {selectedEvent.bus_id} · рейс {selectedEvent.trip_id} ·{" "}
            {new Date(selectedEvent.started_at).toLocaleTimeString("ru-RU", {
              timeZone: timezone,
            })}
          </small>
        </section>
      )}
      {event && !episode && (gap || selectedEvent) && startLng == null && (
        <small>Место события неизвестно · координаты отсутствуют.</small>
      )}
      {selected && (episode || gap) ? (
        <EventCard
          bus={selected}
          episode={episode}
          gap={gap}
          now={playback.at}
          timezone={timezone}
          threshold={recording.routeTolerance}
        />
      ) : selected && !searching ? (
        <BusCard
          bus={selected}
          routeName={names.get(selected.route_id) ?? selected.route_id}
          timezone={timezone}
          replayAt={run === recording ? undefined : playback.at}
          selectStop={selectStop}
          following={following}
          toggleFollowing={() => {
            setFollowing(!following);
          }}
        />
      ) : (
        !archiveReplay && (
          <BusList
            buses={busesOnMap}
            plans={plans}
            names={names}
            routeId={routeId}
            busFilter={filter?.run_trip_id ?? null}
            searching={searching}
            setSearching={setSearching}
            select={selectBus}
            selectStop={(id) => selectStop(id, searching)}
            eventTrips={
              new Set(
                events
                  .filter((e) => !e.value.ended_at)
                  .map((e) => e.bus.run_trip_id),
              )
            }
            filterRoute={selectRoute}
            filterBus={(id) => {
              clear();
              setFitRoutes(true);
              if (id) {
                const bus = run.buses.find((b) => b.run_trip_id === id);
                if (bus) selectBus(bus);
              }
              setBusFilter(
                busesOnMap.find((bus) => bus.run_trip_id === id)?.bus_id ??
                  null,
              );
            }}
          />
        )
      )}
      {selected &&
        selected.run_trip_id === link.tripId &&
        link.replay &&
        link.at !== null && (
          <Button
            component={Link}
            variant="default"
            size="xs"
            to={routes.comparisonFor(
              runId,
              selected.run_trip_id,
              selected.bus_id,
            )}
          >
            Сверка вердиктов
          </Button>
        )}
      {!archiveReplay && !searching && !event && (
        <EventList
          visitEvents={visitEvents}
          episodes={events}
          gaps={gaps}
          selectedId={selectedId}
          live={playback.live}
          timezone={timezone}
          open={selectEvent}
        />
      )}
      <QueryStatus
        query={catalog}
        source="Названия маршрутов"
        failure="Названия маршрутов недоступны."
      />
      {reads.map((query, index) => (
        <QueryStatus
          key={index}
          query={query}
          source={query.data?.direction_id ?? "Плановая трасса"}
          failure="Плановая трасса недоступна."
        />
      ))}
      {!liveOnly && !searching && (
        <Timeline
          run={recording}
          playback={playback}
          timezone={timezone}
          archiveId={
            recording.state !== "running" && (link.replay || !!link.eventId)
              ? runId
              : undefined
          }
        />
      )}
    </section>
  );
}

function useEventTarget(
  startLng?: number,
  startLat?: number,
  endLng?: number,
  endLat?: number,
) {
  return useMemo(() => {
    if (startLng == null || startLat == null) return null;
    if (endLng == null || endLat == null)
      return {
        geometry: { type: "Point" as const, coordinates: [startLng, startLat] },
      };
    return {
      geometry: {
        type: "LineString" as const,
        coordinates: [
          [startLng, startLat],
          [endLng, endLat],
        ],
      },
    };
  }, [startLng, startLat, endLng, endLat]);
}
