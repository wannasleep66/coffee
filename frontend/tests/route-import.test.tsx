// @vitest-environment jsdom
import example from "../public/route-example.json";
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RouteImport } from "../src/features/map/plan/ui/route-import";
import { fetchClient, rqClient } from "../src/shared/api/instance";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("lets the operator retry an invalid file and refreshes the route catalog after upload", async () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  const client = new QueryClient();
  const queryKey = rqClient.queryOptions("get", "/api/routes").queryKey;
  client.setQueryData(queryKey, []);
  const imported = vi.fn();
  const post = vi.spyOn(fetchClient, "POST").mockResolvedValue({
    data: ["r901"],
    response: new Response(null, { status: 201 }),
  });
  const view = render(
    <MantineProvider>
      <QueryClientProvider client={client}>
        <RouteImport onImported={imported} />
      </QueryClientProvider>
    </MantineProvider>,
  );
  const input = view.container.querySelector(
    "input[type=file]",
  ) as HTMLInputElement;
  const click = vi.spyOn(input, "click");
  fireEvent.click(screen.getByRole("button", { name: "Загрузить JSON" }));
  expect(click).toHaveBeenCalledOnce();
  function upload(source: string) {
    const file = new File([source], "route.json", { type: "application/json" });
    Object.defineProperty(file, "text", { value: async () => source });
    fireEvent.change(input, { target: { files: [file] } });
  }
  upload("{");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "некорректный JSON",
  );
  expect(post).not.toHaveBeenCalled();
  post.mockResolvedValueOnce({
    error: await Response.json({ detail: "Not Found" }).json(),
    response: new Response(null, { status: 404 }),
  });
  upload(JSON.stringify(example));
  await screen.findByText("Импорт маршрутов недоступен на сервере (HTTP 404).");
  upload(JSON.stringify(example));
  expect((await screen.findByRole("status")).textContent).toContain("1");
  expect(post).toHaveBeenCalledWith(
    "/api/routes/import",
    expect.objectContaining({ body: example }),
  );
  expect(imported).toHaveBeenCalledOnce();
  expect(client.getQueryState(queryKey)?.isInvalidated).toBe(true);
  view.unmount();
  client.clear();
});
