import { useState } from "react";
import { Alert, Stack, Select, Text } from "@mantine/core";
import { BusList } from "./ui/buses";
import { MapLayers } from "../ui/map-layers";
import type { MapLink } from "@/shared/model/routes";
import { Focusable, Followable } from "@/shared/ui/map";
import { type Bus, type LiveRun } from "./domain/live-run";
import { useLivePlans } from "./model/use-live-plans";
import { usePlayback } from "./model/use-playback";
import { Timeline } from "./ui/timeline";
import { StopVisits } from "./ui/stop-visits";
import { busLayer, stopLayer, LiveLayers } from "./ui/live-layers";

export function LiveTraffic({
  runId,
  run: recording,
  link,
}: {
  runId: string;
  run: LiveRun;
  link: MapLink;
}) {
  const playback = usePlayback(recording, link);
  const run = playback.frame;
  const [stopId, setStopId] = useState<string | null>(null);
  const [requestedTripId, setRequestedTripId] = useState(link.tripId);
  const [selectedBusId, setSelectedBusId] = useState<string>();
  const [following, setFollowing] = useState(Boolean(link.tripId));
  const plans = useLivePlans(runId, recording.buses);
  const stop = plans.stops.find((item) => item.stop_id === stopId);
  const currentByBus = new Map<string, Bus>();
  for (const bus of run.buses) {
    if (run === recording || bus.last_point || !currentByBus.has(bus.bus_id))
      currentByBus.set(bus.bus_id, bus);
  }
  const requested = run.buses.find(
    (bus) => bus.run_trip_id === requestedTripId,
  );
  const selected = selectedBusId
    ? currentByBus.get(selectedBusId)
    : requested && playback.live
      ? currentByBus.get(requested.bus_id)
      : requested;
  const selectedId = selected?.run_trip_id ?? requestedTripId;
  if (selected) currentByBus.set(selected.bus_id, selected);
  const buses = [...currentByBus.values()];
  const timezone = plans.plans[0]?.timezone;
  const outsideRecording =
    link.at !== null &&
    playback.available &&
    (link.at < playback.start || link.at > playback.end);
  const eventId =
    selected && selectedId === link.tripId && playback.at === link.at
      ? link.eventId
      : null;
  const episode =
    eventId && selected
      ? run.tracks.get(selected.run_trip_id)?.episodes.get(eventId)
      : null;
  const position =
    episode?.exit_coordinates ?? selected?.last_point?.coordinates;
  function cameraTarget() {
    if (stop)
      return (
        plans.markers.features.find(
          (marker) => marker.properties?.id === stop.stop_id,
        ) ?? null
      );
    if (!selected) return plans;
    if (!following || position) return null;
    return (
      plans.plans.find(
        (plan) =>
          plan.direction_id === selected.direction_id &&
          plan.plan_version === selected.plan_version,
      ) ?? null
    );
  }

  function selectStop(id: string | null) {
    setStopId(id);
    setRequestedTripId(null);
    setSelectedBusId(undefined);
    setFollowing(false);
  }
  function select(bus?: Bus) {
    setStopId(null);
    setRequestedTripId(null);
    setSelectedBusId(bus?.bus_id);
    setFollowing(Boolean(bus));
  }
  return (
    <Stack>
      {selectedId && !selected && (
        <Alert color="yellow" role="alert">
          В этом прогоне нет выполнения рейса {selectedId}.
        </Alert>
      )}
      {outsideRecording && (
        <Alert color="yellow" role="alert">
          Момент из ссылки находится за пределами доступной записи.
        </Alert>
      )}
      <Timeline run={recording} playback={playback} timezone={timezone} />
      <MapLayers
        interactiveLayerIds={[busLayer, stopLayer]}
        onClick={(event) => {
          const hit = event.features?.find(
            (feature) => feature.layer.id === busLayer,
          );
          if (hit) select(buses.find((bus) => bus.run_trip_id === hit.id));
          else {
            const marker = event.features?.find(
              (feature) => feature.layer.id === stopLayer,
            );
            selectStop(typeof marker?.id === "string" ? marker.id : null);
          }
        }}
      >
        <Focusable target={cameraTarget()}>
          <LiveLayers
            run={{ ...run, buses }}
            selectedId={selectedId}
            eventId={eventId}
            geometry={plans.geometry}
            stops={plans.markers}
            stopId={stopId}
          />
        </Focusable>
        {selected && following && (
          <Followable
            key={selected.run_trip_id}
            coordinates={position ? [position[0], position[1]] : null}
            minZoom={15}
            onInterrupt={() => setFollowing(false)}
          />
        )}
      </MapLayers>
      <Stack gap="sm" miw="min(100%, 270px)" maw="100%">
        <Select
          label="Остановка"
          placeholder="Выберите остановку"
          searchable
          clearable
          value={stopId}
          onChange={selectStop}
          data={plans.stops.map((stop) => ({
            value: stop.stop_id,
            label: stop.name,
          }))}
        />
        {stop && (
          <StopVisits
            key={JSON.stringify([stop.stop_id, recording.state])}
            runId={runId}
            stop={stop}
            running={recording.state === "running"}
            close={() => selectStop(null)}
          />
        )}
        <BusList
          buses={buses}
          selected={selected}
          select={select}
          showTripState={run === recording}
          following={following}
          toggleFollowing={() => setFollowing(!following)}
          timezone={timezone}
        />
      </Stack>
      {plans.failed && (
        <Text role="alert">Часть плановых трасс недоступна.</Text>
      )}
    </Stack>
  );
}
