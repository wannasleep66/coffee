import { useState } from "react";
import {
  Alert,
  Button,
  FileInput,
  Group,
  Modal,
  Stack,
  Text,
} from "@mantine/core";
import { useNavigate } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import { assignmentReady, type Assignment } from "../domain/settings";
import { useTrackImport } from "../model/use-track-import";
import { useTripChoices } from "../model/use-trip-choices";
import { AssignmentFields, CatalogStatus } from "./assignments";
import { RulesFields } from "./settings-fields";

export function ImportTrack({ close }: { close: () => void }) {
  const catalog = useTripChoices();
  const model = useTrackImport();
  const navigate = useNavigate();
  const [editor, setEditor] = useState<Assignment | null>(null);
  const trip = catalog.selectedTrip(model.assignment);
  function back() {
    if (editor) setEditor(null);
    else if (!model.pending) close();
  }
  async function openReport() {
    const result = await model.importTrack();
    if (result) void navigate(routes.reportFor(result.runId, result.runTripId));
  }
  return (
    <Modal
      opened
      onClose={back}
      size={502}
      radius={16}
      padding="lg"
      overlayProps={{ backgroundOpacity: 0.21 }}
      centered
      title={
        <Text fw={700} size="xl">
          {editor ? "План рейса" : "Импорт GPS-трека"}
        </Text>
      }
      closeButtonProps={{
        "aria-label": editor ? "Назад" : "Закрыть окно",
        disabled: model.pending,
      }}
      closeOnEscape={!model.pending}
      closeOnClickOutside={!model.pending}
    >
      {editor ? (
        <Stack>
          <CatalogStatus catalog={catalog} />
          <AssignmentFields
            assignment={editor}
            onChange={setEditor}
            catalog={catalog}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={back}>
              Отмена
            </Button>
            <Button
              disabled={
                !assignmentReady(editor) || !catalog.selectedTrip(editor)
              }
              onClick={() => {
                model.setAssignment(editor);
                setEditor(null);
              }}
            >
              Применить
            </Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            Проверка рейса по записанным наблюдениям
          </Text>
          <FileInput
            label="Выбранный файл"
            placeholder="Выберите GPS-трек"
            accept=".json,application/json"
            clearable
            description="UTF-8 JSON-массив в хронологическом порядке. Поля точки — observed_at с часовым поясом, coordinates [долгота, широта], speed_mps и heading_deg."
            value={model.file}
            disabled={model.pending}
            onChange={model.setFile}
            error={model.fileProblem}
          />
          <Text size="sm" fw={600}>
            План рейса
          </Text>
          <Button
            variant="default"
            disabled={model.pending}
            onClick={() => setEditor(model.assignment)}
          >
            Выбрать автобус и план
          </Button>
          {trip && (
            <Text size="sm">
              {model.assignment.bus_id} · {trip.direction.routeName} ·{" "}
              {trip.trip_id} · версия {trip.plan_version}
            </Text>
          )}
          <Text size="sm" fw={600}>
            Правила оценки
          </Text>
          <fieldset
            disabled={model.pending}
            style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}
          >
            <RulesFields value={model.rules} onChange={model.setRules} />
          </fieldset>
          {model.rulesProblem && (
            <Text c="red" size="sm">
              {model.rulesProblem}
            </Text>
          )}
          {model.error && (
            <Alert role="alert" color="red">
              {model.error}
            </Alert>
          )}
          <Group justify="flex-end">
            <Button variant="default" disabled={model.pending} onClick={back}>
              Отмена
            </Button>
            <Button
              disabled={!model.ready || !trip}
              loading={model.pending}
              onClick={() => void openReport()}
            >
              Импортировать и открыть отчёт
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
