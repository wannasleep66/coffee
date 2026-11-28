// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { onlineManager, useQuery } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueryClientProvider } from "../src/app/providers/query";
import { QueryStatus } from "../src/shared/ui/query-status";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  onlineManager.setOnline(true);
});

it("keeps the last successful read in its section during retry and recovery", async () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  const network = vi.spyOn(navigator, "onLine", "get");
  const read = vi.fn<() => Promise<string[]>>().mockResolvedValueOnce(["№ 7"]);
  function Catalog() {
    const query = useQuery({
      queryKey: ["routes"],
      queryFn: read,
      retry: false,
    });
    return (
      <>
        <QueryStatus
          source="Каталог"
          loading="Загружаем маршруты…"
          failure="Ошибка каталога."
          query={query}
        />
        {query.data?.map((route) => (
          <p key={route}>{route}</p>
        ))}
        {query.data?.length === 0 && <p>Каталог пуст.</p>}
        <button onClick={() => void query.refetch()}>Обновить каталог</button>
      </>
    );
  }
  function section(name: string) {
    return (
      <MantineProvider>
        <QueryClientProvider key={name} section={name}>
          <Catalog />
        </QueryClientProvider>
      </MantineProvider>
    );
  }

  const view = render(section("map"));
  expect(
    screen.getByRole("status", { name: "Загружаем маршруты…" }),
  ).toBeDefined();
  expect(screen.queryByText("Загружаем маршруты…")).toBeNull();
  await screen.findByText("№ 7");
  let completeRefresh!: (routes: string[]) => void;
  read.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        completeRefresh = resolve;
      }),
  );
  fireEvent.click(screen.getByText("Обновить каталог"));
  await vi.waitFor(() => expect(completeRefresh).toBeTypeOf("function"));
  expect(screen.queryByRole("status")).toBeNull();
  expect(view.container.querySelector("time")).toBeNull();
  await act(async () => completeRefresh(["№ 7"]));
  read.mockRejectedValueOnce(new Error("unavailable"));
  fireEvent.click(screen.getByText("Обновить каталог"));
  await screen.findByText(/Ошибка каталога/);
  expect(screen.getByText("№ 7")).toBeDefined();
  const savedAt = view.container.querySelector("time")?.dateTime;
  expect(savedAt).toBeTruthy();

  network.mockReturnValue(false);
  act(() => window.dispatchEvent(new Event("offline")));
  await screen.findByText(/Доступно для чтения/);
  expect(view.container.querySelector("time")?.dateTime).toBe(savedAt);
  view.rerender(section("control"));
  await screen.findByText(/ещё нет снимка/);
  expect(screen.queryByText("№ 7")).toBeNull();
  view.rerender(section("map"));
  expect(await screen.findByText("№ 7")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Повторить" }));

  let finish!: (value: string[]) => void;
  read.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  network.mockReturnValue(true);
  act(() => window.dispatchEvent(new Event("online")));
  await vi.waitFor(() => expect(finish).toBeTypeOf("function"));
  expect(screen.getByText("№ 7")).toBeDefined();
  expect(view.container.querySelector("time")?.dateTime).toBe(savedAt);
  await act(async () => finish([]));
  await screen.findByText("Каталог пуст.");
  expect(screen.queryByText("№ 7")).toBeNull();
});
