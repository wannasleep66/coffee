import { QueryStatus } from "@/shared/ui/query-status";
import { Anchor, Modal, Stack, Text } from "@mantine/core";
import { Link } from "react-router-dom";
import { rqClient } from "@/shared/api/instance";
import type { RunSchemas } from "@/shared/api/schema";
import { routes } from "@/shared/model/routes";
import { TripComparison } from "./trip-comparison";
import { DistanceChart } from "./distance-chart";
import { ScheduleChart } from "./schedule-chart";

export function TripAnalytics({
  trip,
  close,
}: {
  trip: RunSchemas["AnalyticsTrip"];
  close: () => void;
}) {
  const params = {
    path: { run_id: trip.run_id, run_trip_id: trip.run_trip_id },
  };
  const comparison = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/comparison",
    { params },
  );
  const series = rqClient.useQuery(
    "get",
    "/api/runs/{run_id}/trips/{run_trip_id}/series",
    { params },
  );

  return (
    <Modal
      opened
      onClose={close}
      size="xl"
      title={`Аналитика рейса ${trip.trip_id}`}
      closeButtonProps={{ "aria-label": "Закрыть аналитику рейса" }}
    >
      <Stack>
        <Text>
          Маршрут {trip.route_id} · автобус {trip.bus_id}
        </Text>
        <Anchor
          component={Link}
          to={routes.reportFor(trip.run_id, trip.run_trip_id)}
        >
          Открыть отчёт по рейсу
        </Anchor>
        <QueryStatus
          query={comparison}
          source="Сверка"
          loading="Загружаем сверку…"
          failure="Не удалось загрузить сверку."
        />
        {comparison.data && <TripComparison data={comparison.data} />}
        <QueryStatus
          query={series}
          source="Графики"
          loading="Загружаем графики…"
          failure="Не удалось загрузить графики."
        />
        {series.data && (
          <>
            <DistanceChart chart={series.data} />
            <ScheduleChart visits={series.data.visits} />
          </>
        )}
      </Stack>
    </Modal>
  );
}
