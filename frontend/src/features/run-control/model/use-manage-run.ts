import { useOnline } from "@/shared/model/use-online";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import { settingsProblem } from "../domain/settings";
import { commandError } from "./command-error";
import { useCreateRun } from "./use-create-run";
import { useRunScenario, type RepeatSource } from "./use-run-scenario";

const storageKey = "coffee.managed-run";
export function useManageRun(source?: RepeatSource) {
  const online = useOnline();
  const scenario = useRunScenario(source);
  const [knownId, setRunId] = useState(
    () => sessionStorage.getItem(storageKey)?.trim() || null,
  );
  const activeRuns = rqClient.useQuery(
    "get",
    "/api/runs",
    {
      params: { query: { state: "running", limit: 1 } },
    },
    { refetchInterval: 5000 },
  );
  const runId = activeRuns.data?.items[0]?.run_id ?? knownId;
  const client = useQueryClient();
  const create = useCreateRun();
  const [invalidCopy, setInvalidCopy] = useState(false);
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
  const settings = scenario.settings;
  const problem =
    settingsProblem(settings) ??
    (scenario.unchanged ? undefined : scenario.problem);
  const missing =
    status.error &&
    "code" in status.error &&
    status.error.code === "run_not_found";
  const run = status.data ?? (missing ? undefined : accepted);
  const active = run?.state === "running" || Boolean(runId && !run && !missing);
  const canStart =
    online &&
    activeRuns.isSuccess &&
    !activeRuns.data.items.length &&
    !active &&
    !problem &&
    !create.pending;
  const canStop = run?.state === "running";
  async function startRun() {
    if (!canStart) return;
    setInvalidCopy(false);
    const created = await create.submit(
      source && scenario.unchanged
        ? { source_run_id: source.run_id }
        : settings,
    );
    if (source && created?.run_id === source.run_id) {
      setInvalidCopy(true);
      return;
    }
    if (created) {
      setRunId(created.run_id);
      sessionStorage.setItem(storageKey, created.run_id);
      await client.invalidateQueries({ queryKey: ["get", "/api/runs"] });
      return created;
    }
  }
  return {
    online,
    status,
    scenario,
    activeRuns,
    problem,
    canStart,
    canStop,
    starting: create.pending,
    run,
    runId,
    startRun,
    error: invalidCopy
      ? "Сервер вернул исходный прогон. Повторите запуск."
      : create.error && commandError(create.error),
    statusError: status.error && commandError(status.error),
  };
}
