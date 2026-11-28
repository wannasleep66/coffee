import { useEffect, useEffectEvent } from "react";
import { Centrifuge, UnauthorizedError } from "centrifuge";
import { fetchClient } from "../api/instance";

function createRealtimeClient(getSessionToken: () => string) {
  const url = new URL("/connection/websocket", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return new Centrifuge(url.toString(), {
    async getToken() {
      const { data, response } = await fetchClient.POST(
        "/api/realtime/subscription",
        {
          headers: { Authorization: `Bearer ${getSessionToken()}` },
        },
      );
      if (response.status === 401 || response.status === 403)
        throw new UnauthorizedError("Сессия недействительна");
      if (!data) throw new Error("Не удалось получить токен подключения");
      return data.token;
    },
  });
}

export type RealtimeEvent = {
  type: string;
  payload: Record<string, unknown>;
};

export type RealtimeOptions<Event extends RealtimeEvent> = {
  sessionId: string;
  getSessionToken: () => string;
  channel: string;
  isEvent: (event: unknown) => event is Event;
  onEvent: (event: Event) => void;
  onResubscribed?: () => void;
  onSubscriptionChange?: (connected: boolean) => void;
};

export function useRealtime<Event extends RealtimeEvent>(
  options: RealtimeOptions<Event> | null,
) {
  const sessionId = options?.sessionId;
  const channel = options?.channel;

  const tokenFor = useEffectEvent((owner: string) => {
    if (!options || options.sessionId !== owner)
      throw new UnauthorizedError("Сессия недействительна");
    return options.getSessionToken();
  });
  const dispatch = useEffectEvent(
    (owner: string, source: string, data: unknown) => {
      if (options?.sessionId !== owner || options.channel !== source) return;
      if (options.isEvent(data)) options.onEvent(data);
    },
  );
  const resync = useEffectEvent((owner: string, source: string) => {
    if (options?.sessionId === owner && options.channel === source)
      options.onResubscribed?.();
  });

  const connectionChanged = useEffectEvent(
    (owner: string, source: string, connected: boolean) => {
      if (options?.sessionId === owner && options.channel === source)
        options.onSubscriptionChange?.(connected);
    },
  );

  useEffect(() => {
    if (!sessionId || !channel) return;
    const client = createRealtimeClient(() => tokenFor(sessionId));
    const subscription = client.newSubscription(channel);
    let subscribedOnce = false;

    subscription.on("publication", ({ data }) =>
      dispatch(sessionId, channel, data),
    );
    subscription.on("subscribed", () => {
      connectionChanged(sessionId, channel, true);
      if (subscribedOnce) resync(sessionId, channel);
      subscribedOnce = true;
    });
    subscription.on("subscribing", () =>
      connectionChanged(sessionId, channel, false),
    );
    subscription.on("unsubscribed", () =>
      connectionChanged(sessionId, channel, false),
    );
    subscription.subscribe();
    client.connect();

    return () => {
      subscription.removeAllListeners();
      client.removeSubscription(subscription);
      client.disconnect();
    };
  }, [sessionId, channel]);
}
