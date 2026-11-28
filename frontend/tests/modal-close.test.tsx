// @vitest-environment jsdom
import { CloseIcon } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { type ReactNode } from "react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
import { UIProvider } from "../src/app/providers/ui";
import { AnalyticsFilters } from "../src/features/analytics/ui/analytics-filters";
import { Component as Archive } from "../src/features/run-archive/run-archive.page";
import { Component as RunControl } from "../src/features/run-control/run-control.page";
import {
  defaultMotion,
  defaultRules,
  emptyAssignment,
} from "../src/features/run-control/domain/settings";
import { StopRun } from "../src/features/run-control/ui/stop-run";
import { RunExport } from "../src/features/run-export";

vi.mock("@/features/map", () => ({ LiveMapButton: () => null }));
beforeAll(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(cleanup);

function show(element: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { enabled: false } },
  });
  client.setQueryData(["simulation-draft"], {
    motion: defaultMotion,
    rules: defaultRules,
    randomEvents: false,
    buses: [{ id: "bus", assignment: emptyAssignment("bus"), events: [] }],
  });
  render(
    <QueryClientProvider client={client}>
      <UIProvider>
        <MemoryRouter>
          <Routes>
            <Route element={<Outlet context={{ toggle: null }} />}>
              <Route index element={element} />
            </Route>
          </Routes>
        </MemoryRouter>
      </UIProvider>
    </QueryClientProvider>,
  );
}

const cases: [string, ReactNode, string[]][] = [
  ["Фильтры прогонов", <Archive />, ["Фильтры прогонов"]],
  ["Импорт GPS-трека", <Archive />, ["Проверить GPS-трек"]],
  ["План рейса", <Archive />, ["Проверить GPS-трек", "Выбрать автобус и план"]],
  [
    "Фильтры аналитики",
    <AnalyticsFilters
      params={new URLSearchParams()}
      trips={[]}
      search={vi.fn()}
    />,
    ["Все прогоны"],
  ],
  ["Маршруты и рейсы", <RunControl />, ["Выбрать маршруты"]],
  ["Параметры движения", <RunControl />, ["Настроить"]],
  ["Сгенерировать сценарий", <RunControl />, ["Сгенерировать сценарий"]],
  ["Добавить событие", <RunControl />, ["Добавить событие"]],
  ["Пробка", <RunControl />, ["Добавить событие", "Пробка"]],
  ["Завершить прогон № 1?", <StopRun runId="1" />, ["Завершить"]],
  ["Выгрузка данных", <RunExport runId="1" />, ["Выгрузка данных"]],
];
it.each(cases)(
  "closes «%s» with the cross in one click",
  async (title, element, steps) => {
    show(element);
    for (const name of steps) {
      fireEvent.click(await screen.findByRole("button", { name, exact: true }));
    }
    const dialog = await screen.findByRole("dialog", { name: title });
    const close = within(dialog).getByRole("button", { name: /^Закрыть/ });
    const reference = render(<CloseIcon />);
    expect(close.querySelector("path")?.getAttribute("d")).toBe(
      reference.container.querySelector("path")!.getAttribute("d"),
    );
    fireEvent.click(close);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  },
);
