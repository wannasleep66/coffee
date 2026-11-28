import { useRef } from "react";
import { rqClient } from "@/shared/api/instance";
import type { Simulation, TrackImport } from "../domain/settings";

type Request = Simulation | TrackImport | { source_run_id: string };

function requestBody(request: Request) {
  if ("assignments" in request) {
    return {
      body: request,
      bodySerializer: () =>
        JSON.stringify({
          ...request,
          assignments: request.assignments.map(
            ({ repeat_forever, ...assignment }) =>
              repeat_forever ? { ...assignment, repeat_forever } : assignment,
          ),
        }),
    };
  }
  if (!("file" in request)) return { body: request };

  const { file, rules, ...assignment } = request;
  return {
    // OpenAPI types the binary part as a string. Send the selected File on the wire.
    body: { ...assignment, rules, file: file.name },
    bodySerializer: () => {
      const form = new FormData();
      for (const [field, value] of Object.entries(assignment))
        form.set(field, value);
      form.set(
        "rules",
        new Blob([JSON.stringify(rules)], { type: "application/json" }),
      );
      form.set("file", file);
      return form;
    },
  };
}

export function useCreateRun() {
  const attempt = useRef<{
    signature: string;
    file?: File;
    key: string;
  } | null>(null);
  const busy = useRef(false);
  const mutation = rqClient.useMutation("post", "/api/runs", { retry: false });

  async function submit(request: Request) {
    if (busy.current) return;
    busy.current = true;
    try {
      const signature = JSON.stringify(request);
      const file = "file" in request ? request.file : undefined;
      if (
        attempt.current?.signature !== signature ||
        attempt.current.file !== file
      )
        attempt.current = {
          signature,
          file,
          key: crypto.getRandomValues(new Uint32Array(4)).join("-"),
        };
      const run = await mutation.mutateAsync({
        params: { header: { "idempotency-key": attempt.current.key } },
        ...requestBody(request),
      });
      attempt.current = null;
      return run;
    } catch {
      // The mutation exposes the error; retrying the same input reuses its key.
      return;
    } finally {
      busy.current = false;
    }
  }
  return {
    submit,
    created: mutation.data,
    pending: mutation.isPending,
    error: mutation.error,
    clearError: mutation.reset,
  };
}
