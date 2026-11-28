import { useRef, useState } from "react";
import { useQueries } from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import { emptyAssignment, type Assignment } from "../domain/settings";
import {
  eventProblem,
  newEvent,
  type EventKind,
  type ScenarioEvent,
} from "../domain/scenario";

type Bus = { id: number; assignment: Assignment; events: ScenarioEvent[] };

export function useRunScenario() {
  const [buses, setBuses] = useState<Bus[]>([
    { id: 1, assignment: emptyAssignment("bus-1"), events: [] },
  ]);
  const nextBus = useRef(2);
  const nextEvent = useRef(1);
  const tripIds = [
    ...new Set(
      buses
        .filter((bus) => bus.events.some((e) => "visit_id" in e))
        .map((bus) => bus.assignment.trip_id)
        .filter(Boolean),
    ),
  ];
  const plans = useQueries({
    queries: tripIds.map((trip_id) =>
      rqClient.queryOptions("get", "/api/trips/{trip_id}/resolved-plan", {
        params: { path: { trip_id } },
      }),
    ),
  });

  function changeBus(id: number, change: (bus: Bus) => Bus) {
    setBuses((rows) => rows.map((bus) => (bus.id === id ? change(bus) : bus)));
  }
  function setAssignment(id: number, assignment: Assignment) {
    changeBus(id, (bus) => ({ ...bus, assignment }));
  }
  function addBus() {
    const id = nextBus.current++;
    setBuses((rows) => {
      let number = rows.length + 1;
      while (
        rows.some((bus) => bus.assignment.bus_id.trim() === "bus-" + number)
      )
        number++;
      return [
        ...rows,
        { id, assignment: emptyAssignment("bus-" + number), events: [] },
      ];
    });
  }
  function removeBus(id: number) {
    setBuses((rows) =>
      rows.length > 1 ? rows.filter((bus) => bus.id !== id) : rows,
    );
  }
  function addEvent(id: number, kind: EventKind) {
    const event = newEvent(kind, "event-" + nextEvent.current++);
    changeBus(id, (bus) => ({ ...bus, events: [...bus.events, event] }));
  }
  function updateEvent(id: number, event: ScenarioEvent) {
    changeBus(id, (bus) => ({
      ...bus,
      events: bus.events.map((e) =>
        e.scenario_id === event.scenario_id ? event : e,
      ),
    }));
  }
  function removeEvent(id: number, scenarioId: string) {
    changeBus(id, (bus) => ({
      ...bus,
      events: bus.events.filter((e) => e.scenario_id !== scenarioId),
    }));
  }

  const rows = buses.map((bus) => {
    const plan = plans[tripIds.indexOf(bus.assignment.trip_id)];
    const visits =
      plan?.data?.plan_version === bus.assignment.plan_version
        ? plan.data.visits
        : [];
    let visitProblem: string | undefined;
    if (plan?.isPaused && !plan.data)
      visitProblem = "Нет снимка посещений рейса.";
    else if (plan?.isPending) visitProblem = "Загружаем посещения рейса…";
    else if (plan?.isError && !plan.data)
      visitProblem = "Не удалось загрузить посещения рейса.";
    else if (
      plan?.data &&
      plan.data.plan_version !== bus.assignment.plan_version
    )
      visitProblem =
        "Версия плана изменилась. Обновите каталог и выберите рейс снова.";
    const events = bus.events.map((event) => ({
      event,
      problem:
        ("visit_id" in event && visitProblem) ||
        eventProblem(event, visits, bus.events),
    }));
    return {
      ...bus,
      visits,
      events,
      plan,
      refreshVersion:
        plan?.data && plan.data.plan_version !== bus.assignment.plan_version
          ? plan.refetch
          : undefined,
    };
  });
  const assignments = buses.map(({ assignment }) => ({
    ...assignment,
    bus_id: assignment.bus_id.trim(),
  }));
  const scenario = buses.flatMap((bus) =>
    bus.events.map((event) => ({
      ...event,
      bus_id: bus.assignment.bus_id.trim(),
    })),
  );
  return {
    rows,
    assignments,
    scenario,
    problem: rows.flatMap((row) => row.events).find((e) => e.problem)?.problem,
    setAssignment,
    addBus,
    removeBus,
    addEvent,
    updateEvent,
    removeEvent,
  };
}
