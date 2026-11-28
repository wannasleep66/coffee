import { QueryStatus } from "@/shared/ui/query-status";
import { useState } from "react";
import { Alert, Stack, Select } from "@mantine/core";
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
  const [selectedId, setSelectedId] = useState(link.tripId);
  const [following, setFollowing] = useState(Boolean(link.tripId));
  const plans = useLivePlans(runId, recording.buses);
  const stop = plans.stops.find((item) => item.stop_id === stopId);
  const selected = run.buses.find((bus) => bus.run_trip_id === selectedId);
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
    setSelectedId(null);
    setFollowing(false);
  }
  function select(bus?: Bus) {
    setStopId(null);
    setSelectedId(bus?.run_trip_id ?? null);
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
          if (hit) select(run.buses.find((bus) => bus.run_trip_id === hit.id));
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
            run={run}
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
          buses={run.buses}
          selected={selected}
          select={select}
          showTripState={run === recording}
          following={following}
          toggleFollowing={() => setFollowing(!following)}
          timezone={timezone}
        />
      </Stack>
      {plans.reads.map((query, index) => (
        <QueryStatus
          key={index}
          query={query}
          source={query.data?.direction_id ?? "Плановая трасса"}
          loading="Загружаем плановую трассу…"
          failure="Плановая трасса недоступна."
        />
      ))}
    </Stack>
  );
}
