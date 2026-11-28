import { useParams } from "react-router-dom";
import { Dashboard, SummaryPanel } from "./ui/summary-panel";

export function Component() {
  const { runId = "" } = useParams();
  return (
    <SummaryPanel>
      <Dashboard key={runId} runId={runId} />
    </SummaryPanel>
  );
}
