// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import type { PropsWithChildren } from "react";
import { afterEach, expect, it, vi } from "vitest";

const request = vi.hoisted(() => {
  vi.stubEnv("VITE_API_URL", "http://coffee.test");
  const fetch = vi.fn<typeof globalThis.fetch>();
  vi.stubGlobal("fetch", fetch);
  return fetch;
});
import {
  defaultMotion,
  defaultRules,
  emptyAssignment,
} from "../src/features/run-control/domain/settings";
import { useCreateRun } from "../src/features/run-control/model/use-create-run";

afterEach(cleanup);

it.each([false, true])(
  "only sends repeat_forever for buses set to loop (first bus looping: %s)",
  async (loop) => {
    const client = new QueryClient();
    const { result } = renderHook(useCreateRun, {
      wrapper: ({ children }: PropsWithChildren) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    });
    const assignments = Array.from({ length: 5 }, (_, i) => ({
      ...emptyAssignment("bus-" + i),
      plan_version: "v1",
      trip_id: "ring",
      repeat_forever: loop && i === 0,
    }));
    const settings = {
      motion: defaultMotion,
      rules: defaultRules,
      scenario: [],
      random_events: false,
      assignments,
    };
    request.mockResolvedValueOnce(
      Response.json({ run_id: "run", state: "running", assignments: [] }),
    );
    await act(async () => {
      await result.current.submit(settings);
    });
    const sent = request.mock.lastCall?.[0] as Request;
    expect(await sent.json()).toEqual({
      ...settings,
      assignments: assignments.map(({ bus_id, trip_id, plan_version }, i) => ({
        bus_id,
        trip_id,
        plan_version,
        ...(loop && i === 0 && { repeat_forever: true }),
      })),
    });
  },
);
