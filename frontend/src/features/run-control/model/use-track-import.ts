import { useOnline } from "@/shared/model/use-online";
import { trackFileProblem } from "../domain/track-file";
import { useEffect, useState } from "react";
import {
  assignmentReady,
  defaultRules,
  defaultMotion,
  parameterProblem,
  emptyAssignment,
} from "../domain/settings";
import { useCreateRun } from "./use-create-run";
import { commandError } from "./command-error";

export function useTrackImport() {
  const [assignment, setAssignment] = useState(() => emptyAssignment("bus-1"));
  const [rules, setRules] = useState(defaultRules);
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState<{ file: File; problem?: string }>();
  useEffect(() => {
    if (!file) return;
    let current = true;
    void trackFileProblem(file).then((problem) => {
      if (current) setChecked({ file, problem });
    });
    return () => {
      current = false;
    };
  }, [file]);
  const create = useCreateRun();
  const online = useOnline();
  const rulesProblem = parameterProblem(defaultMotion, rules);
  const ready =
    online &&
    assignmentReady(assignment) &&
    file !== null &&
    checked?.file === file &&
    !checked.problem &&
    !rulesProblem &&
    !create.pending;
  async function importTrack() {
    if (!ready) return;
    const run = await create.submit({
      bus_id: assignment.bus_id.trim(),
      trip_id: assignment.trip_id,
      plan_version: assignment.plan_version,
      rules,
      file,
    });
    if (run)
      return { runId: run.run_id, runTripId: run.assignments[0].run_trip_id };
  }
  return {
    assignment,
    setAssignment(next: typeof assignment) {
      create.clearError();
      setAssignment(next);
    },
    rules,
    setRules(next: typeof rules) {
      create.clearError();
      setRules(next);
    },
    file,
    setFile(next: File | null) {
      create.clearError();
      setFile(next);
    },
    fileProblem: checked?.file === file ? checked?.problem : undefined,
    rulesProblem,
    ready,
    pending: create.pending,
    error: create.error && commandError(create.error),
    importTrack,
  };
}
