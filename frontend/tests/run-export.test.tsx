// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeAll, expect, it, vi } from "vitest";

const request = vi.hoisted(() => {
  vi.stubEnv("VITE_API_URL", "http://coffee.test");
  const fetch = vi.fn<typeof globalThis.fetch>();
  vi.stubGlobal("fetch", fetch);
  return fetch;
});
import { RunExport } from "../src/features/run-export";

beforeAll(() => {
  HTMLElement.prototype.scrollIntoView = vi.fn();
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
});
afterEach(cleanup);

it("retries the selected dataset and format for all trips and only confirms a downloaded file", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MantineProvider env="test">
        <RunExport runId="run" />
      </MantineProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Выгрузка данных" }));
  const dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByText("Все рейсы прогона")).toBeTruthy();
  fireEvent.click(dialog.getByRole("radio", { name: /Эталонные события/ }));
  fireEvent.click(dialog.getByRole("combobox", { name: "Формат" }));
  fireEvent.click(await screen.findByRole("option", { name: "JSON" }));
  const submit = dialog.getByRole<HTMLButtonElement>("button", {
    name: "Скачать JSON",
  });

  let respond!: (response: Response) => void;
  request.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        respond = resolve;
      }),
  );
  fireEvent.click(submit);
  await vi.waitFor(() => expect(submit.disabled).toBe(true));
  expect(dialog.queryByRole("status")).toBeNull();
  fireEvent.click(submit);
  expect(request).toHaveBeenCalledTimes(1);
  respond(new Response("unavailable", { status: 503 }));
  await dialog.findByRole("alert");

  request.mockResolvedValueOnce(
    new Response("<html></html>", { headers: { "Content-Type": "text/html" } }),
  );
  fireEvent.click(submit);
  await dialog.findByRole("alert");
  expect(dialog.queryByRole("status")).toBeNull();

  Object.defineProperty(URL, "createObjectURL", {
    configurable: true,
    value: () => "blob:export",
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    configurable: true,
    value: () => {},
  });
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  request.mockResolvedValueOnce(Response.json([]));
  fireEvent.click(submit);
  expect((await dialog.findByRole("status")).textContent).toContain(
    "reference-events.json",
  );
  expect(click).toHaveBeenCalledTimes(1);
  expect(request).toHaveBeenCalledTimes(3);
  for (const [input] of request.mock.calls) {
    const sent = input as Request;
    expect(sent.url).toBe(
      "http://coffee.test/api/runs/run/datasets/reference-events",
    );
    expect(sent.headers.get("Accept")).toBe("application/json");
  }
});
