import { useOnline } from "@/shared/model/use-online";
import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import {
  defaultMotion,
  defaultRules,
  settingsProblem,
  type Simulation,
} from "../domain/settings";
import { commandError } from "./command-error";
import { useCreateRun } from "./use-create-run";
import { useRunScenario } from "./use-run-scenario";

const storageKey = "coffee.managed-run";
export function useManageRun() {
  const online = useOnline();
  const scenario = useRunScenario();
  const [rules, setRules] = useState(defaultRules);
  const [motion, setMotion] = useState(defaultMotion);
  const [randomEvents, setRandomEvents] = useState(true);
  const [runId, setRunId] = useState(
    () => sessionStorage.getItem(storageKey)?.trim() || null,
  );
  const client = useQueryClient();
  const create = useCreateRun();
  const accepted =
    create.created?.run_id === runId ? create.created : undefined;
  const path = "/api/runs/{run_id}";
  const params = { path: { run_id: runId ?? "" } };
  const status = rqClient.useQuery(
    "get",
    path,
    { params },
    {
      enabled: !!runId,
      refetchInterval: (query) =>
        (query.state.data ?? accepted)?.state === "running" ? 2000 : false,
    },
  );
  const stop = rqClient.useMutation("patch", path, { retry: false });
  const stopping = useRef(false);
  const settings: Simulation = {
    assignments: scenario.assignments,
    motion,
    rules,
    scenario: scenario.scenario,
    random_events: randomEvents,
  };
  const problem = settingsProblem(settings) ?? scenario.problem;
  const missing =
    status.error &&
    "code" in status.error &&
    status.error.code === "run_not_found";
  const run = status.data ?? (missing ? undefined : accepted);
  const active = run?.state === "running" || Boolean(runId && !run && !missing);
  const canStart =
    online && !active && !problem && !create.pending && !stop.isPending;
  const canStop = run?.state === "running" && !stop.isPending;
  async function startRun() {
    if (!canStart) return;
    stop.reset();
    const created = await create.submit(settings);
    if (created) {
      setRunId(created.run_id);
      sessionStorage.setItem(storageKey, created.run_id);
    }
  }
  async function finishRun() {
    if (!online || !runId || !canStop || stopping.current) return;
    stopping.current = true;
    try {
      const stopped = await stop.mutateAsync({
        params,
        body: { state: "stopped" },
      });
      const { queryKey } = rqClient.queryOptions("get", path, { params });
      await client.cancelQueries({ queryKey, exact: true });
      client.setQueryData(queryKey, stopped);
    } catch {
      await status.refetch();
    } finally {
      stopping.current = false;
    }
  }
  const error = stop.error ?? create.error;
  return {
    online,
    status,
    scenario,
    rules,
    setRules,
    motion,
    setMotion,
    randomEvents,
    setRandomEvents,
    problem,
    canStart,
    canStop,
    starting: create.pending,
    stopping: stop.isPending,
    run,
    runId,
    startRun,
    finishRun,
    error: error && commandError(error),
    statusError: status.error && commandError(status.error),
  };
}
