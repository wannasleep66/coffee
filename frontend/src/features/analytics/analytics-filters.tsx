import { Button, Group, Stack, TextInput } from "@mantine/core";

const fields = { run_id: "Прогон", route_id: "Маршрут", bus_id: "Автобус" };

export function AnalyticsFilters({
  params,
  search,
}: {
  params: URLSearchParams;
  search: (params: URLSearchParams) => void;
}) {
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const next = new URLSearchParams();
        new FormData(event.currentTarget).forEach((value, key) => {
          if (typeof value === "string" && value.trim())
            next.set(key, value.trim());
        });
        search(next);
      }}
    >
      <Stack gap="xs">
        {Object.entries(fields).map(([name, label]) => (
          <TextInput
            key={name}
            name={name}
            label={label}
            defaultValue={params.get(name) ?? ""}
          />
        ))}
        <Group>
          <Button type="submit">Применить фильтры</Button>
          {params.size > 0 && (
            <Button
              variant="subtle"
              type="button"
              onClick={(event) => {
                event.currentTarget.form?.reset();
                search(new URLSearchParams());
              }}
            >
              Сбросить
            </Button>
          )}
        </Group>
      </Stack>
    </form>
  );
}
