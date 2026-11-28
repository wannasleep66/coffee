import { Button } from "@mantine/core";
import { Link } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { useOnline } from "@/shared/model/use-online";
import { Dashboard, DashboardSkeleton, SummaryPanel } from "./ui/summary-panel";
import classes from "./ui/summary-panel.module.css";
import { info } from "./ui/assets";

export function Component() {
  const online = useOnline();
  const runs = rqClient.useQuery(
    "get",
    "/api/runs",
    {
      params: { query: { state: "running", limit: 1 } },
    },
    { refetchInterval: 5000 },
  );
  const active = runs.data?.items[0];
  return (
    <SummaryPanel runId={active?.run_id}>
      <QueryStatus
        query={runs}
        source="Активный прогон"
        loading="Ищем активный прогон…"
        skeleton={<DashboardSkeleton />}
        failure="Не удалось загрузить активный прогон."
      />
      {active && (
        <Dashboard key={active.run_id} runId={active.run_id} overview />
      )}
      {online && runs.isSuccess && runs.data.items.length === 0 && (
        <>
          <div className={classes.Empty} data-empty-summary>
            <img src={info} alt="" width="24" height="24" />
            <h2>Прогон ещё не запущен</h2>
            <p>Здесь появятся автобусы на линии и последние события.</p>
            <Button
              className={classes.Primary}
              component={Link}
              to={routes.runControl}
            >
              Новый прогон
            </Button>
          </div>
          <Button
            component={Link}
            to={routes.plan}
            variant="default"
            className={classes.Secondary}
          >
            Проверить план маршрута
          </Button>
        </>
      )}
    </SummaryPanel>
  );
}
