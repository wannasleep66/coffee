import { Menu } from "@mantine/core";
import { Marker } from "react-map-gl/maplibre";
import type { RunSchemas } from "@/shared/api/schema";
import { eventNames } from "../../domain/event-names";
import classes from "../../live-traffic.module.css";

type DetectedEvent = RunSchemas["DetectedEvent"];

export function VisitEventMarkers({
  events,
  selectedId,
  timezone,
  select,
}: {
  events: DetectedEvent[];
  selectedId: string | null;
  timezone?: string;
  select: (tripId: string, eventId: string) => void;
}) {
  const groups = new Map<string, DetectedEvent[]>();
  for (const event of events) {
    if (!event.coordinates || (selectedId && selectedId !== event.run_trip_id))
      continue;
    const key = event.coordinates.join(",");
    const group = groups.get(key);
    if (group) group.push(event);
    else groups.set(key, [event]);
  }
  const clock = new Intl.DateTimeFormat("ru-RU", {
    timeZone: timezone,
    timeStyle: "medium",
  });
  return [...groups].map(([key, group]) => {
    const [longitude, latitude] = group[0].coordinates!;
    return (
      <Marker
        key={key}
        longitude={longitude}
        latitude={latitude}
        anchor="bottom-left"
        offset={[4, -4]}
      >
        <Menu position="top" withinPortal>
          <Menu.Target>
            <button
              className={classes.EventPin}
              aria-label={"События у остановки · " + group.length}
              onClick={(e) => e.stopPropagation()}
            >
              !{group.length > 1 && <span> · {group.length}</span>}
            </button>
          </Menu.Target>
          <Menu.Dropdown>
            {group
              .sort(
                (a, b) => Date.parse(b.started_at) - Date.parse(a.started_at),
              )
              .map((event) => (
                <Menu.Item
                  key={event.run_trip_id + "/" + event.event_id}
                  onClick={(e) => {
                    e.stopPropagation();
                    select(event.run_trip_id, event.event_id);
                  }}
                >
                  {eventNames[event.kind]} · {event.bus_id} ·{" "}
                  {clock.format(Date.parse(event.started_at))}
                </Menu.Item>
              ))}
          </Menu.Dropdown>
        </Menu>
      </Marker>
    );
  });
}
