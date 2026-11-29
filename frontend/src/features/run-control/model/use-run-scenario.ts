import { useState } from "react";
import type { RunSchemas } from "@/shared/api/schema";
import {
  hashKey,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { rqClient } from "@/shared/api/instance";
import {
  defaultMotion,
  defaultRules,
  type Assignment,
  type Motion,
  type Rules,
  type Simulation,
} from "../domain/settings";
import { eventProblem, type ScenarioEvent } from "../domain/scenario";

export type DraftBus = {
  id: string;
  assignment: Assignment;
  events: ScenarioEvent[];
};
type Draft = {
  buses: DraftBus[];
  motion: Motion;
  rules: Rules;
  randomEvents: boolean;
};
const initialDraft: Draft = {
  buses: [],
  randomEvents: true,
  motion: defaultMotion,
  rules: defaultRules,
};
const key = ["simulation-draft"];

export type RepeatSource = Pick<
  RunSchemas["RunDetail"],
  "run_id" | "assignments"
> & { settings: Simulation };

function copyDraft(settings: Simulation): Draft {
  return {
    randomEvents: settings.random_events ?? true,
    motion: settings.motion,
    rules: settings.rules,
    buses: settings.assignments.map((assignment) => ({
      id: assignment.bus_id,
      assignment,
      events: settings.scenario.flatMap(({ bus_id, ...event }) =>
        bus_id === assignment.bus_id ? [event] : [],
      ),
    })),
  };
}

export function useRunScenario(source?: RepeatSource) {
  const [original] = useState(() => source && copyDraft(source.settings));
  const [copy, setCopy] = useState(original);
  const client = useQueryClient();
  const { data: regularDraft } = useQuery({
    queryKey: key,
    queryFn: () => initialDraft,
    initialData: initialDraft,
    enabled: false,
    gcTime: Infinity,
  });
  const draft = copy ?? regularDraft;
  function apply(patch: Partial<Draft>) {
    if (copy) {
      setCopy({ ...copy, ...patch });
      return;
    }
    client.setQueryData<Draft>(key, (current) => ({
      ...(current ?? initialDraft),
      ...patch,
    }));
  }
  const unchanged = !!original && hashKey([draft]) === hashKey([original]);
  const savedTrip = (assignment: Assignment) =>
    unchanged
      ? source?.assignments.find(
          (trip) =>
            trip.bus_id === assignment.bus_id &&
            trip.trip_id === assignment.trip_id &&
            trip.plan_version === assignment.plan_version,
        )
      : undefined;
  const planKey = (a: Assignment) =>
    JSON.stringify([a.trip_id, a.plan_version, savedTrip(a)?.run_trip_id]);
  const assignments = new Map(
    draft.buses.map(({ assignment }) => [planKey(assignment), assignment]),
  );
  const planKeys = [...assignments.keys()];
  const plans = useQueries({
    queries: [...assignments.values()].map((assignment) => {
      const saved = savedTrip(assignment);
      return saved && source
        ? rqClient.queryOptions(
            "get",
            "/api/runs/{run_id}/trips/{run_trip_id}/plan",
            {
              params: {
                path: { run_id: source.run_id, run_trip_id: saved.run_trip_id },
              },
            },
            { staleTime: Infinity },
          )
        : rqClient.queryOptions("get", "/api/trips/{trip_id}/resolved-plan", {
            params: { path: { trip_id: assignment.trip_id } },
          });
    }),
  });
  const rows = draft.buses.map((bus) => {
    const plan = plans[planKeys.indexOf(planKey(bus.assignment))];
    const visits =
      plan.data?.plan_version === bus.assignment.plan_version
        ? plan.data.visits
        : [];
    return { ...bus, visits, plan };
  });
  function saveEvent(id: string, event: ScenarioEvent) {
    apply({
      buses: draft.buses.map((bus) => {
        const events = bus.events.filter(
          (other) => other.scenario_id !== event.scenario_id,
        );
        return { ...bus, events: bus.id === id ? [...events, event] : events };
      }),
    });
  }
  function removeEvent(id: string) {
    apply({
      buses: draft.buses.map((bus) => ({
        ...bus,
        events: bus.events.filter((event) => event.scenario_id !== id),
      })),
    });
  }
  const events = draft.buses.flatMap((bus) =>
    bus.events.map((event) => ({ ...event, bus_id: bus.assignment.bus_id })),
  );
  if (source) {
    const order = new Map(
      source.settings.scenario.map((event, index) => [
        event.scenario_id,
        index,
      ]),
    );
    events.sort(
      (a, b) =>
        (order.get(a.scenario_id) ?? order.size) -
        (order.get(b.scenario_id) ?? order.size),
    );
  }
  return {
    unchanged,
    draft,
    rows,
    apply,
    saveEvent,
    removeEvent,
    settings: {
      random_events: draft.randomEvents,
      motion: draft.motion,
      rules: draft.rules,
      assignments: draft.buses.map((bus) => bus.assignment),
      scenario: events,
    },
    problem: rows
      .flatMap((bus) =>
        bus.events.map((event) => eventProblem(event, bus.visits, bus.events)),
      )
      .find(Boolean),
  };
}
