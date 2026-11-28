import { useId, useState } from "react";
import { describeEvent } from "@/features/run-control";
import {
  CollapsibleList,
  DisclosureButton,
} from "@/shared/ui/collapsible-list";
import type { RunSchemas } from "@/shared/api/schema";
import { kinds } from "../model/use-run-archive";
import classes from "../run-archive.module.css";

const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });

export function ArchiveParameters({ run }: { run: RunSchemas["RunDetail"] }) {
  const [expanded, setExpanded] = useState(false);
  const detailsId = useId();
  const motion = run.settings?.motion;
  const r = run.rules;
  const useMinutes =
    r.early_tolerance_s % 60 === 0 && r.late_tolerance_s % 60 === 0;
  const divisor = useMinutes ? 60 : 1;
  return (
    <>
      <h2>
        <DisclosureButton
          controls={detailsId}
          expanded={expanded}
          onToggle={() => setExpanded(!expanded)}
        >
          Параметры и действовавшие правила
        </DisclosureButton>
      </h2>
      <dl className={classes.Rules}>
        <dt>Движение</dt>
        <dd>
          Автобусов {run.bus_count}
          {motion && (
            <>
              {" "}
              · GPS {motion.gps_interval_s} с · до{" "}
              {number.format(motion.max_speed_mps * 3.6)} км/ч
            </>
          )}
        </dd>
        <dt>Сход с трассы</dt>
        <dd>
          &gt;{r.route_tolerance_m} м ·{" "}
          {r.fail_on_deviation ? "незачёт при сходе" : "допускается для зачёта"}
        </dd>
        <dt>Расписание</dt>
        <dd>
          −{r.early_tolerance_s / divisor} / +{r.late_tolerance_s / divisor}{" "}
          {useMinutes ? "мин" : "с"} · ≥
          {number.format(r.min_confirmed_fraction * 100)}% подтверждений
        </dd>
      </dl>
      <div id={detailsId} hidden={!expanded}>
        {expanded && (
          <div className={classes.AdditionalRules}>
            <dl className={classes.Rules}>
              <dt>Радиус остановки</dt>
              <dd>{r.stop_radius_m} м</dd>
              <dt>Допустимый разрыв GPS</dt>
              <dd>{r.max_gps_gap_s} с</dd>
              <dt>Допуск сопоставления</dt>
              <dd>{r.match_tolerance_s} с</dd>
              <dt>Незачёт при нарушении расписания</dt>
              <dd>{r.fail_on_schedule_violation ? "Да" : "Нет"}</dd>

              <dt>ID прогона</dt>
              <dd>{run.run_id}</dd>
              <dt>Маршруты</dt>
              <dd>{run.route_ids.join(", ")}</dd>
              {motion && (
                <>
                  <dt>Разгон / торможение</dt>
                  <dd>
                    {motion.acceleration_mps2} / {motion.braking_mps2} м/с²
                  </dd>
                  <dt>Стоянка</dt>
                  <dd>{motion.dwell_s} с</dd>
                  <dt>Разброс скорости / координат</dt>
                  <dd>
                    {motion.speed_variation_mps} м/с · {motion.gps_jitter_m} м
                  </dd>
                </>
              )}
            </dl>
            <CollapsibleList
              title="События сценария"
              countSeparator=" "
              count={
                (run.settings?.scenario.length ?? 0) +
                (run.generated_scenario?.length ?? 0)
              }
            >
              {() => (
                <>
                  {run.generated_scenario?.map((e) => (
                    <p key={e.scenario_id}>
                      {kinds[e.kind]} · автобус {e.bus_id} · {describeEvent(e)}{" "}
                      · случайное событие
                    </p>
                  ))}
                  {run.settings?.scenario.map((e) => (
                    <p key={e.scenario_id}>
                      {kinds[e.kind]} · автобус {e.bus_id} · {describeEvent(e)}
                    </p>
                  ))}
                </>
              )}
            </CollapsibleList>
          </div>
        )}
      </div>
    </>
  );
}
