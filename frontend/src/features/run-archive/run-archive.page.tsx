import { Alert, Button, Stack, Text, Title } from "@mantine/core";
import { ArchiveEntry } from "./archive-entry";
import { ArchiveSearch } from "./archive-search";
import { useRunArchive } from "./use-run-archive";

export function Component() {
  const archive = useRunArchive();
  return (
    <Stack>
      <Title order={2}>Архив прогонов</Title>
      <ArchiveSearch
        key={JSON.stringify(archive.filters)}
        filters={archive.filters}
        search={archive.search}
      />
      {archive.invalid && (
        <Alert color="red">
          Проверьте параметры поиска и повторите запрос.
        </Alert>
      )}
      {archive.pending && <Text role="status">Загружаем прогоны…</Text>}
      {archive.error && (
        <Alert color="red">
          Не удалось загрузить архив.{" "}
          <Button variant="subtle" onClick={() => void archive.reload()}>
            Повторить
          </Button>
        </Alert>
      )}
      {archive.items?.map((run) => (
        <ArchiveEntry key={run.run_id} run={run} />
      ))}
      {archive.items?.length === 0 && (
        <Text>По заданным условиям прогонов нет.</Text>
      )}
      {archive.hasNext && (
        <Button onClick={archive.next}>Следующая страница</Button>
      )}
      {archive.cursor && (
        <Button
          variant="subtle"
          onClick={() => archive.search(archive.filters)}
        >
          К началу списка
        </Button>
      )}
    </Stack>
  );
}
