import type { PropsWithChildren } from "react";
import {
  useRealtime,
  type RealtimeEvent,
  type RealtimeOptions,
} from "@/shared/model/realtime";

export function RealtimeProvider<Event extends RealtimeEvent>({
  children,
  options,
}: PropsWithChildren<{ options: RealtimeOptions<Event> | null }>) {
  useRealtime(options);
  return children;
}
