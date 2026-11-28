import { useState } from "react";
import { Accordion, Alert, Button, Select, Stack } from "@mantine/core";
import {
  useRunExport,
  type Dataset,
  type ExportFormat,
} from "./use-run-export";

type Assignment = { run_trip_id: string; trip_id: string; bus_id: string };

const datasets: { value: Dataset; label: string }[] = [
  { value: "gps", label: "GPS-точки" },
  { value: "reference-events", label: "Эталонные события" },
  { value: "detected-events", label: "Обнаруженные события" },
];

export function RunExport({
  runId,
  assignments,
  initialTripId,
}: {
  runId: string;
  assignments: Assignment[];
  initialTripId?: string | null;
}) {
  const [tripId, setTripId] = useState(initialTripId ?? "");
  const [dataset, setDataset] = useState<Dataset>("gps");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const download = useRunExport();

  function save() {
    download.mutate(
      { runId, runTripId: tripId || undefined, dataset, format },
      {
        onSuccess: ({ blob, filename }) => {
          const url = URL.createObjectURL(blob);
          const anchor = document.createElement("a");
          anchor.href = url;
          anchor.download = filename;
          anchor.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        },
      },
    );
  }

  return (
    <Accordion variant="contained">
      <Accordion.Item value="export">
        <Accordion.Control>Выгрузка данных</Accordion.Control>
        <Accordion.Panel>
          <Stack gap="xs">
            <Select
              label="Область выгрузки"
              allowDeselect={false}
              data={[
                { value: "", label: "Весь прогон" },
                ...assignments.map((trip) => ({
                  value: trip.run_trip_id,
                  label: `Рейс ${trip.trip_id} · автобус ${trip.bus_id}`,
                })),
              ]}
              value={tripId}
              onChange={(value) => setTripId(value ?? "")}
            />
            <Select
              label="Набор данных"
              allowDeselect={false}
              data={datasets}
              value={dataset}
              onChange={(value) => {
                const selected = datasets.find((item) => item.value === value);
                if (selected) setDataset(selected.value);
              }}
            />
            <Select
              label="Формат файла"
              allowDeselect={false}
              data={[
                { value: "csv", label: "CSV" },
                { value: "json", label: "JSON" },
              ]}
              value={format}
              onChange={(value) => {
                if (value === "csv" || value === "json") setFormat(value);
              }}
            />
            <Button onClick={save} loading={download.isPending}>
              Скачать файл
            </Button>
            {download.isError && (
              <Alert color="red" role="alert">
                {download.error.message}
              </Alert>
            )}
          </Stack>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
