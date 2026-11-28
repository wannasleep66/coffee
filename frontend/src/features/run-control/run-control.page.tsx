import { Tabs, Title } from "@mantine/core";
import { useTripChoices } from "./model/use-trip-choices";
import { ImportTrack } from "./ui/import-track";
import { ManageRun } from "./ui/manage-run";

export function Component() {
  const catalog = useTripChoices();
  return (
    <>
      <Title order={2}>Управление прогонами</Title>
      <Tabs defaultValue="simulation">
        <Tabs.List>
          <Tabs.Tab value="simulation">Симуляция</Tabs.Tab>
          <Tabs.Tab value="import">Импорт трека</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="simulation" pt="sm">
          <ManageRun catalog={catalog} />
        </Tabs.Panel>
        <Tabs.Panel value="import" pt="sm">
          <ImportTrack catalog={catalog} />
        </Tabs.Panel>
      </Tabs>
    </>
  );
}
