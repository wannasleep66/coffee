import { useOnline } from "@/shared/model/use-online";
import { useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";

export function useRepeatRun(
  run: Pick<RunSchemas["RunSummary"], "source" | "run_id">,
) {
  const online = useOnline();
  const cache = useQueryClient();
  const key = useRef<string | null>(null);
  const mutation = rqClient.useMutation("post", "/api/runs", {
    onSuccess: () => {
      key.current = null;
      void cache.invalidateQueries({ queryKey: ["get", "/api/runs"] });
    },
  });
  const unavailable =
    run.source === "import"
      ? "Импортированный трек нельзя повторить как симуляцию."
      : null;
  function repeat() {
    if (!online || unavailable || mutation.isPending) return;
    key.current ??= crypto.randomUUID();
    mutation.mutate({
      body: { source_run_id: run.run_id },
      params: { header: { "idempotency-key": key.current } },
    });
  }
  const code =
    mutation.error && "code" in mutation.error
      ? mutation.error.code
      : undefined;
  return {
    online,
    repeat,
    pending: mutation.isPending,
    newRunId: mutation.data?.run_id,
    unavailable,
    error: mutation.isError
      ? code === "run_not_repeatable"
        ? "Этот прогон нельзя повторить."
        : "Не удалось повторить прогон. Попробуйте ещё раз."
      : null,
  };
}
