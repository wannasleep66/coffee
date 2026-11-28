import { QueryStatus } from "@/shared/ui/query-status";
import {
  Alert,
  Button,
  Checkbox,
  Group,
  Radio,
  Stack,
  Text,
  Title,
  UnstyledButton,
} from "@mantine/core";
import type { DirectionPlan } from "../domain/direction-plan";
import { useTripSchedule } from "../model/use-trip-schedule";
import classes from "./trip-schedule.module.css";

type TripScheduleProps = {
  plan: DirectionPlan;
  refreshDirection: () => Promise<unknown>;
  selectedStop?: string | number;
  showStops: boolean;
  toggleStops: () => void;
  selectVisit: (id: string) => void;
};

export function TripSchedule({
  plan,
  refreshDirection,
  selectedStop,
  showStops,
  toggleStops,
  selectVisit,
}: TripScheduleProps) {
  const { trip, selectTrip, times, query, missing, mismatch, refresh } =
    useTripSchedule(plan, refreshDirection);
  return (
    <Stack
      gap="sm"
      component="section"
      aria-label="Рейсы и остановки направления"
    >
      {plan.trips.length ? (
        <Radio.Group
          label="Рейсы направления"
          value={trip?.id ?? ""}
          onChange={selectTrip}
        >
          <Group mt="xs">
            {plan.trips.map((item) => (
              <Radio key={item.id} value={item.id} label={item.label} />
            ))}
          </Group>
        </Radio.Group>
      ) : (
        <Text>У направления нет рейсов.</Text>
      )}
      {trip && (
        <QueryStatus
          query={query}
          source="Расписание"
          loading="Загружаем расписание…"
          failure={
            missing
              ? "Рейс больше недоступен."
              : "Не удалось загрузить расписание."
          }
          retry={refresh}
          retryLabel={
            missing ? "Обновить список рейсов" : "Обновить расписание"
          }
        />
      )}
      {mismatch && (
        <Alert color="orange" role="alert">
          Версии расписания и направления расходятся.
          <Button variant="subtle" onClick={refresh}>
            Обновить расписание
          </Button>
        </Alert>
      )}
      <Title order={2} size="h3">
        Остановки
      </Title>
      <Checkbox
        label="Показать на карте"
        checked={showStops}
        onChange={toggleStops}
      />
      <ol className={classes.Visits}>
        {plan.visits.map((visit, index) => (
          <li key={visit.id}>
            <UnstyledButton
              className={classes.Visit}
              aria-pressed={selectedStop === visit.stopId}
              onClick={() => selectVisit(visit.stopId)}
            >
              {index + 1}. {visit.name}
              {times?.has(visit.id) && (
                <Text component="span" display="block" size="sm">
                  {times.get(visit.id)}
                </Text>
              )}
            </UnstyledButton>
          </li>
        ))}
      </ol>
    </Stack>
  );
}
