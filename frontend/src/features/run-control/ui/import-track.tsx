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
import {
  assignmentReady,
  defaultMotion,
  parameterProblem,
  type Assignment,
  type Rules,
} from "../domain/settings";
import { useTrackImport } from "../model/use-track-import";
import type { useTripChoices } from "../model/use-trip-choices";
import { AssignmentFields, CatalogStatus } from "./assignments";
import { RulesFields } from "./settings-fields";

type Catalog = ReturnType<typeof useTripChoices>;
type Editor =
  { kind: "plan"; value: Assignment } | { kind: "rules"; value: Rules };

export function ImportTrack({
  catalog,
  close,
}: {
  catalog: Catalog;
  close: () => void;
}) {
  const model = useTrackImport();
  const navigate = useNavigate();
  const [editor, setEditor] = useState<Editor | null>(null);
  const trip = catalog.selectedTrip(model.assignment);
  const rulesProblem =
    editor?.kind === "rules" && parameterProblem(defaultMotion, editor.value);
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
          {editor?.kind === "plan"
            ? "План рейса"
            : editor
              ? "Правила оценки"
              : "Импорт GPS-трека"}
        </Text>
      }
      closeButtonProps={{ "aria-label": "Назад", disabled: model.pending }}
      closeOnEscape={!model.pending}
      closeOnClickOutside={!model.pending}
    >
      {editor ? (
        <Stack>
          {editor.kind === "plan" ? (
            <>
              <CatalogStatus catalog={catalog} />
              <AssignmentFields
                assignment={editor.value}
                onChange={(value) => setEditor({ kind: "plan", value })}
                catalog={catalog}
              />
            </>
          ) : (
            <>
              <RulesFields
                expanded
                value={editor.value}
                onChange={(value) => setEditor({ kind: "rules", value })}
              />
              {rulesProblem && (
                <Text c="red" size="sm">
                  {rulesProblem}
                </Text>
              )}
            </>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={back}>
              Отмена
            </Button>
            <Button
              disabled={
                editor.kind === "plan"
                  ? !assignmentReady(editor.value) ||
                    !catalog.selectedTrip(editor.value)
                  : Boolean(rulesProblem)
              }
              onClick={() => {
                if (editor.kind === "plan") model.setAssignment(editor.value);
                else model.setRules(editor.value);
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
            onClick={() => setEditor({ kind: "plan", value: model.assignment })}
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
          <Button
            variant="default"
            disabled={model.pending}
            onClick={() => setEditor({ kind: "rules", value: model.rules })}
          >
            Изменить правила
          </Button>
          <Text size="sm">
            Отклонение до {model.rules.route_tolerance_m} м · расписание −
            {model.rules.early_tolerance_s} / +{model.rules.late_tolerance_s} с
          </Text>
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
