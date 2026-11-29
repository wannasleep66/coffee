import classes from "./summary-panel.module.css";
export function SummaryMetrics({
  busesOnLine,
  busCount,
  openDeviations,
  passed,
  failed,
}: {
  busesOnLine: number;
  busCount: number;
  openDeviations: number;
  passed: number;
  failed: number;
}) {
  return (
    <dl className={classes.Metrics}>
      <div>
        <dt>На линии</dt>
        <dd>
          {busesOnLine} / {busCount}
        </dd>
      </div>
      <div>
        <dt>Открытые сходы</dt>
        <dd data-tone="danger">{openDeviations}</dd>
      </div>
      <div>
        <dt>С зачётом</dt>
        <dd data-tone="success">{passed}</dd>
      </div>
      <div>
        <dt>С незачётом</dt>
        <dd data-tone="danger">{failed}</dd>
      </div>
    </dl>
  );
}
