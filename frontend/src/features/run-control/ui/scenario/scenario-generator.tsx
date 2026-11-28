import { CollapsibleList } from "@/shared/ui/collapsible-list";
import {
  Alert,
  Button,
  Group,
  Modal,
  MultiSelect,
  NumberInput,
  SimpleGrid,
  Stack,
  Text,
} from "@mantine/core";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { rqClient } from "@/shared/api/instance";
import {
  eventKinds,
  generateEvents,
  pick,
  type EventChances,
} from "../../domain/generate-scenario";
import { eventLabels } from "../../domain/scenario";
import type { DraftBus } from "../../model/use-run-scenario";
import type { useTripChoices } from "../../model/use-trip-choices";
import { CatalogStatus } from "../assignments";

export function ScenarioGenerator({
  catalog,
  hasBuses,
  close,
  apply,
}: {
  catalog: ReturnType<typeof useTripChoices>;
  hasBuses: boolean;
  close: () => void;
  apply: (buses: DraftBus[]) => void;
}) {
  const client = useQueryClient();
  const [count, setCount] = useState<number | string>(5);
  const [routes, setRoutes] = useState<string[]>([]);
  const [chances, setChances] = useState<EventChances>({
    traffic: 40,
    early: 15,
    late: 25,
    detour: 0,
    gps_loss: 20,
    gps_noise: 20,
    gps_outlier: 10,
  });
  const [preview, setPreview] = useState<DraftBus[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const choices = (catalog.catalog.data ?? []).map((route) => ({
    value: route.route_id,
    label: route.name,
  }));
  const pools = choices
    .filter((route) => !routes.length || routes.includes(route.value))
    .map((route) =>
      catalog.trips.filter((trip) => trip.direction.routeId === route.value),
    )
    .filter((pool) => pool.length);
  const valid =
    typeof count === "number" &&
    Number.isSafeInteger(count) &&
    count > 0 &&
    count <= 500;
  async function generate() {
    if (!valid || !pools.length) return;
    setBusy(true);
    setError("");
    setPreview(null);
    try {
      const assignments = Array.from({ length: count }, () =>
        pick(pick(pools)),
      );
      const trips = [...new Set(assignments)];
      const plans = new Map(
        await Promise.all(
          trips.map(async (trip) => {
            const plan = await client.fetchQuery(
              rqClient.queryOptions(
                "get",
                "/api/trips/{trip_id}/resolved-plan",
                { params: { path: { trip_id: trip.trip_id } } },
              ),
            );
            if (plan.plan_version !== trip.plan_version)
              throw new Error(
                "План рейса изменился. Откройте выбор маршрутов заново.",
              );
            return [trip, plan] as const;
          }),
        ),
      );
      const directions = new Set(
        trips.map((trip) => trip.direction.direction_id),
      );
      const detours = new Set<string>();
      if (chances.detour > 0)
        await Promise.all(
          [...directions].map(async (id) => {
            try {
              await client.fetchQuery(
                rqClient.queryOptions(
                  "get",
                  "/api/directions/{direction_id}/detour",
                  { params: { path: { direction_id: id } } },
                  { retry: false },
                ),
              );
              detours.add(id);
            } catch (e) {
              if (!(
                e &&
                typeof e === "object" &&
                "code" in e &&
                e.code === "detour_not_available"
              ))
                throw e;
            }
          }),
        );
      setPreview(
        assignments.map((trip, i) => {
          const busId = "bus-" + (i + 1);
          return {
            id: busId,
            assignment: {
              bus_id: busId,
              repeat_forever: false,
              trip_id: trip.trip_id,
              plan_version: trip.plan_version,
            },
            events: generateEvents(
              plans.get(trip)!.visits,
              chances,
              detours.has(trip.direction.direction_id),
            ),
          };
        }),
      );
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Не удалось загрузить планы рейсов. Повторите генерацию.",
      );
    } finally {
      setBusy(false);
    }
  }
  function update() {
    setPreview(null);
    setError("");
  }
  return (
    <Modal
      opened
      centered
      size="lg"
      title="Сгенерировать сценарий"
      onClose={close}
    >
      <Stack>
        <CatalogStatus catalog={catalog} />
        <NumberInput
          label="Число автобусов"
          description="От 1 до 500"
          min={1}
          max={500}
          allowDecimal={false}
          value={count}
          disabled={busy}
          onChange={(value) => {
            setCount(value);
            update();
          }}
        />
        <MultiSelect
          label="Маршруты"
          placeholder="Все маршруты"
          searchable
          clearable
          data={choices}
          value={routes}
          disabled={busy}
          onChange={(value) => {
            setRoutes(value);
            update();
          }}
        />
        <Text fw={600}>Вероятность каждого события на автобус, %</Text>
        <Text size="sm">
          0 исключает событие. Объезды доступны на направлениях с объездным
          путём.
        </Text>
        <SimpleGrid cols={{ base: 1, xs: 2 }}>
          {eventKinds.map((kind) => (
            <NumberInput
              key={kind}
              label={eventLabels[kind]}
              min={0}
              max={100}
              allowDecimal={false}
              clampBehavior="strict"
              value={chances[kind]}
              disabled={busy}
              onChange={(value) => {
                setChances({ ...chances, [kind]: Number(value) });
                update();
              }}
            />
          ))}
        </SimpleGrid>
        {!pools.length && !catalog.loading && (
          <Text>Для выбранных маршрутов нет доступных рейсов.</Text>
        )}
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        {preview && (
          <div>
            <CollapsibleList
              title="Автобусы"
              count={preview.length}
              actions={
                <Text size="sm">
                  Событий ·{" "}
                  {preview.reduce((sum, bus) => sum + bus.events.length, 0)}
                </Text>
              }
            >
              {() => (
                <div style={{ maxHeight: 180, overflowY: "auto" }}>
                  {preview.map((bus) => (
                    <Text size="sm" key={bus.id}>
                      {bus.assignment.bus_id} · {bus.assignment.trip_id} ·{" "}
                      {bus.events.map((e) => eventLabels[e.kind]).join(", ") ||
                        "без событий"}
                    </Text>
                  ))}
                </div>
              )}
            </CollapsibleList>
            {hasBuses && (
              <Text size="sm">
                При применении текущие назначения и события в черновике будут
                заменены.
              </Text>
            )}
          </div>
        )}
        <Group justify="end">
          <Button variant="default" onClick={close}>
            Отмена
          </Button>
          <Button
            variant={preview ? "default" : "filled"}
            loading={busy}
            disabled={
              !valid || !pools.length || catalog.loading || catalog.failed
            }
            onClick={() => void generate()}
          >
            {preview ? "Другой вариант" : "Сгенерировать"}
          </Button>
          {preview && <Button onClick={() => apply(preview)}>Применить</Button>}
        </Group>
      </Stack>
    </Modal>
  );
}
