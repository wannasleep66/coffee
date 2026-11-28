import { useEffect, useEffectEvent } from "react";
import type { MapEventType } from "maplibre-gl";
import { useMap } from "react-map-gl/maplibre";

type FollowableProps = {
  coordinates: readonly [longitude: number, latitude: number] | null;
  minZoom?: number;
  onInterrupt: () => void;
};

export function Followable({
  coordinates,
  minZoom,
  onInterrupt,
}: FollowableProps) {
  const { current: map } = useMap();
  const interrupt = useEffectEvent(onInterrupt);
  const lng = coordinates?.[0];
  const lat = coordinates?.[1];

  useEffect(() => {
    if (!map) return;
    let interrupted = false;
    function onMoveStart({ originalEvent }: MapEventType["movestart"]) {
      if (!originalEvent || originalEvent.type === "resize") return;
      interrupted = true;
      interrupt();
    }
    map.on("movestart", onMoveStart);
    return () => {
      map.off("movestart", onMoveStart);
      if (!interrupted && map.isEasing()) map.stop();
    };
  }, [map]);

  useEffect(() => {
    if (!map || lng === undefined || lat === undefined) return;
    map.easeTo({
      center: [lng, lat],
      zoom:
        minZoom === undefined ? undefined : Math.max(map.getZoom(), minZoom),
      duration: 500,
    });
  }, [map, lng, lat, minZoom]);

  return null;
}
