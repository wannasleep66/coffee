import { Alert, Button, FileInput, Stack } from "@mantine/core";
import { useNavigate } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { useTrackImport } from "../model/use-track-import";
import type { useTripChoices } from "../model/use-trip-choices";
import { AssignmentFields, CatalogStatus } from "./assignment-fields";
import { RulesFields } from "./settings-fields";

export function ImportTrack({
  catalog,
}: {
  catalog: ReturnType<typeof useTripChoices>;
}) {
  const model = useTrackImport();
  const navigate = useNavigate();
  async function openReport() {
    const result = await model.importTrack();
    if (result) void navigate(routes.reportFor(result.runId, result.runTripId));
  }
  return (
    <Stack>
      <CatalogStatus catalog={catalog} />
      <AssignmentFields
        assignment={model.assignment}
        onChange={model.setAssignment}
        catalog={catalog}
      />
      <RulesFields value={model.rules} onChange={model.setRules} />
      <FileInput
        label="Файл GPS-наблюдений"
        description="JSON-массив наблюдений в хронологическом порядке, UTF-8."
        accept=".json,application/json"
        clearable
        value={model.file}
        onChange={model.setFile}
      />
      {model.error && (
        <Alert role="alert" color="red">
          {model.error}
        </Alert>
      )}
      <Button
        disabled={!model.ready}
        loading={model.pending}
        onClick={() => void openReport()}
      >
        Загрузить и открыть отчёт
      </Button>
    </Stack>
  );
}
