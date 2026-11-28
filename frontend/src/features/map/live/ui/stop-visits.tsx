import { Button, Skeleton, Table } from "@mantine/core";
import { Link } from "react-router-dom";
import { visitLabel } from "@/features/trip-report";
import { routes } from "@/shared/model/routes";
import { QueryStatus } from "@/shared/ui/query-status";
import { useStopVisits } from "../model/use-stop-visits";
import { Chevron } from "@/shared/ui/chevron";
import classes from "../live-traffic.module.css";

export function StopVisits({
  runId,
  stop,
  running,
  close,
  selectBus,
}: {
  runId: string;
  stop: { stop_id: string; name: string; timezone: string };
  running: boolean;
  close: () => void;
  selectBus: (id: string) => void;
}) {
  const visits = useStopVisits(runId, stop.stop_id, running);
  const time = new Intl.DateTimeFormat("ru-RU", {
    timeZone: stop.timezone,
    hour: "2-digit",
    minute: "2-digit",
  });
  return (
    <section className={classes.StopCard} aria-label="Карточка остановки">
      <header>
        <div>
          <h2>{stop.name}</h2>
          <small>Остановка · {stop.timezone}</small>
        </div>
        <button
          className={classes.Close}
          onClick={close}
          aria-label="Закрыть карточку остановки"
        >
          <Chevron />
        </button>
      </header>
      <h3>Проезды автобусов</h3>
      <QueryStatus
        query={visits}
        source="Проезды остановки"
        failure="Не удалось загрузить проезды."
      />
      {visits.data?.length === 0 && <p>Проездов на этой остановке пока нет.</p>}
      {(visits.isLoading || !!visits.data?.length) && (
        <Table aria-label="Проезды за весь прогон" aria-busy={visits.isLoading}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Автобус · рейс</Table.Th>
              <Table.Th>План → факт</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {visits.isLoading &&
              [0, 1, 2].map((row) => (
                <Table.Tr key={row} aria-hidden="true">
                  <Table.Td>
                    <Skeleton height={14} />
                    <Skeleton mt={4} height={12} width="60%" />
                  </Table.Td>
                  <Table.Td>
                    <Skeleton height={16} />
                  </Table.Td>
                </Table.Tr>
              ))}
            {visits.data?.map(({ bus_id, trip_id, run_trip_id, visit }) => (
              <Table.Tr key={JSON.stringify([run_trip_id, visit.visit_id])}>
                <Table.Td>
                  <Link to={routes.reportFor(runId, run_trip_id)}>
                    Автобус {bus_id} · {trip_id}
                  </Link>
                  <small>{visitLabel(visit)}</small>
                </Table.Td>
                <Table.Td>
                  <time title={visit.planned_at}>
                    {time.format(Date.parse(visit.planned_at))}
                  </time>{" "}
                  →{" "}
                  {visit.observed_at ? (
                    <time title={visit.observed_at}>
                      {time.format(Date.parse(visit.observed_at))}
                    </time>
                  ) : (
                    "—"
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {visits.data?.[0] && (
        <Button
          variant="default"
          size="xs"
          onClick={() => selectBus(visits.data[0].run_trip_id)}
        >
          К автобусу {visits.data[0].bus_id}
        </Button>
      )}
    </section>
  );
}
