import { useOnline } from "@/shared/model/use-online";
import { useState } from "react";
import {
  assignmentReady,
  defaultRules,
  emptyAssignment,
} from "../domain/settings";
import { useCreateRun } from "./use-create-run";
import { commandError } from "./command-error";

export function useTrackImport() {
  const [assignment, setAssignment] = useState(() => emptyAssignment("bus-1"));
  const [rules, setRules] = useState(defaultRules);
  const [file, setFile] = useState<File | null>(null);
  const create = useCreateRun();
  const online = useOnline();
  const ready =
    online && assignmentReady(assignment) && file !== null && !create.pending;
  async function importTrack() {
    if (!ready) return;
    const run = await create.submit({
      ...assignment,
      bus_id: assignment.bus_id.trim(),
      rules,
      file,
    });
    if (run)
      return { runId: run.run_id, runTripId: run.assignments[0].run_trip_id };
  }
  return {
    assignment,
    setAssignment,
    rules,
    setRules,
    file,
    setFile,
    ready,
    pending: create.pending,
    error: create.error && commandError(create.error),
    importTrack,
  };
}
