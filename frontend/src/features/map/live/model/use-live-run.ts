import { useEffect, useRef, useState } from "react";
import {
  onlineManager,
  skipToken,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { updateStopVisit } from "./use-stop-visits";
import { loadRun } from "../api/load-run";
import { applyEvent, livePollInterval, type LiveRun } from "../domain/live-run";
import { isLiveEvent, type LiveEvent } from "../domain/live-event";

type Feed = {
  event: (event: LiveEvent) => void;
  connection: (connected: boolean) => void;
  refresh: () => void;
  poll: () => void;
};

export function useLiveRun(runId: string) {
  const queries = useQueryClient();
  const snapshot = useQuery<LiveRun | null>({
    queryKey: ["live-recording", runId],
    queryFn: skipToken,
    structuralSharing: false,
  });
  const [fetching, setFetching] = useState(false);
  const [error, setError] = useState<string>();
  const [connected, setConnected] = useState(false);
  const feed = useRef<Feed | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const key = ["live-recording", runId];
    let current = queries.getQueryData<LiveRun | null>(key) ?? undefined;
    let pending: LiveEvent[] = [];
    let historySnapshot: Pick<LiveRun, "at" | "revision"> | undefined;
    let loading = false;
    let socket = false;
    let needsFullSync = true;
    let retrySoon = false;

    async function refresh(full: boolean) {
      if (full) needsFullSync = true;
      if (loading || controller.signal.aborted || !onlineManager.isOnline())
        return;
      loading = true;
      setFetching(true);
      const baseline = needsFullSync ? undefined : current;
      needsFullSync = false;
      try {
        const snapshot = await loadRun(
          runId,
          controller.signal,
          baseline,
          baseline && historySnapshot?.at,
        );
        if (controller.signal.aborted) return;
        if (snapshot === null) {
          queries.setQueryData(key, null);
          return;
        }
        if (!current || snapshot.revision >= current.revision) {
          current = snapshot;
          historySnapshot = { at: snapshot.at, revision: snapshot.revision };
        }
        const ordered = pending.sort(
          (a, b) => a.payload.revision - b.payload.revision,
        );
        pending = [];
        for (const [index, event] of ordered.entries()) {
          const updated = applyEvent(current, event);
          if (!updated) {
            pending = ordered.slice(index);
            needsFullSync = true;
            break;
          }
          current = updated;
        }
        queries.setQueryData(key, current);
        setError(undefined);
      } catch (failure) {
        if (controller.signal.aborted) return;
        needsFullSync = true;
        setError(
          failure instanceof Error
            ? failure.message
            : "Не удалось обновить эфир.",
        );
      } finally {
        loading = false;
        if (!controller.signal.aborted) setFetching(false);
        if (retrySoon) {
          retrySoon = false;
          void refresh(true);
        }
      }
    }
    function event(message: LiveEvent) {
      if (
        message.payload.run_id !== runId ||
        (current && message.payload.revision <= current.revision)
      )
        return;
      const baseline = !loading && !needsFullSync ? current : undefined;
      if (message.type === "visit_updated") {
        const { visit, run_trip_id } = message.payload;
        const inSequence =
          baseline !== undefined &&
          message.payload.revision === baseline.revision + 1;
        updateStopVisit(queries, runId, run_trip_id, visit, inSequence);
      }
      if (baseline) {
        const updated = applyEvent(baseline, message);
        if (updated) {
          current = updated;
          queries.setQueryData(key, updated);
          return;
        }
      }
      pending.push(message);
      if (!loading) void refresh(true);
    }
    feed.current = {
      event,
      connection(online) {
        socket = online;
        setConnected(online);
        if (online) {
          if (loading) retrySoon = true;
          else void refresh(true);
        }
      },
      poll() {
        // Quality samples and detector gaps arrive through history, even in realtime.
        const pollingLiveRun = !socket && current?.state === "running";
        const historyBehind =
          current &&
          historySnapshot &&
          current.revision > historySnapshot.revision;
        if (needsFullSync || pollingLiveRun || historyBehind)
          void refresh(needsFullSync);
      },
      refresh: () => {
        if (loading) retrySoon = true;
        else void refresh(true);
      },
    };
    void refresh(true);
    const unsubscribe = onlineManager.subscribe((online) => {
      if (online) {
        if (loading) retrySoon = true;
        else void refresh(true);
      }
    });
    return () => {
      unsubscribe();
      controller.abort();
      feed.current = null;
    };
  }, [queries, runId]);

  const interval = livePollInterval(
    !connected && snapshot.data?.state === "running"
      ? snapshot.data.gpsIntervalS
      : undefined,
  );
  useEffect(() => {
    const timer = window.setInterval(() => feed.current?.poll(), interval);
    return () => window.clearInterval(timer);
  }, [interval]);

  return {
    run: snapshot.data,
    dataUpdatedAt: snapshot.dataUpdatedAt,
    fetching,
    error,
    connected,
    refresh: () => feed.current?.refresh(),
    subscription: {
      channel: "public:run_" + runId,
      isEvent: isLiveEvent,
      onEvent: (event: LiveEvent) => feed.current?.event(event),
      onSubscriptionChange: (online: boolean) =>
        feed.current?.connection(online),
    },
  };
}
