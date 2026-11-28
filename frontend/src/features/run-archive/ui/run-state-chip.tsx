import type { RunSchemas } from "@/shared/api/schema";
import { states } from "../model/run-state";
import classes from "./run-state-chip.module.css";

export function RunStateChip({
  state,
  detail = false,
}: {
  state: RunSchemas["RunState"];
  detail?: boolean;
}) {
  return (
    <span
      className={classes.RunStateChip}
      data-state={state}
      data-detail={detail || undefined}
    >
      {states[state]}
    </span>
  );
}
