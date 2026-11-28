import { Alert, Button, Group, Modal, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { check, minus } from "./assets";
import classes from "./run-export.module.css";
import {
  useRunExport,
  type Dataset,
  type ExportFormat,
} from "./use-run-export";

type Assignment = { run_trip_id: string; trip_id: string; bus_id: string };
type Scope =
  | { assignments: Assignment[]; initialTripId?: string; trip?: never }
  | { trip: Assignment; assignments?: never; initialTripId?: never };

const datasets: { value: Dataset; label: string; description: string }[] = [
  {
    value: "gps",
    label: "GPS-точки",
    description: "Время, координаты, скорость, курс",
  },
  {
    value: "reference-events",
    label: "Эталонные события",
    description: "Заложенные события и интервалы симулятора",
  },
  {
    value: "detected-events",
    label: "Обнаруженные события",
    description: "Тип события, начало, окончание и параметры",
  },
];

function tripLabel(trip: Assignment) {
  return `Рейс ${trip.trip_id} · автобус ${trip.bus_id}`;
}

export function RunExport({
  runId,
  assignments,
  initialTripId,
  trip,
}: { runId: string } & Scope) {
  const [opened, setOpened] = useState(false);
  const [tripId, setTripId] = useState("");
  const [dataset, setDataset] = useState<Dataset>("gps");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const download = useRunExport();
  function open() {
    setTripId(trip?.run_trip_id ?? initialTripId ?? "");
    setDataset("gps");
    setFormat("csv");
    download.reset();
    setOpened(true);
  }
  function close() {
    if (!download.isPending) setOpened(false);
  }
  return (
    <>
      <Button variant="default" onClick={open}>
        Выгрузка данных
      </Button>
      <Modal
        opened={opened}
        onClose={close}
        size={510}
        radius={16}
        padding="lg"
        yOffset="min(12.5dvh, 112px)"
        overlayProps={{ color: "#112738", backgroundOpacity: 0.21 }}
        classNames={{ header: classes.Header, title: classes.Title }}
        closeButtonProps={{
          "aria-label": "Назад",
          disabled: download.isPending,
          icon: "Назад",
          className: classes.Back,
        }}
        title="Выгрузка данных"
      >
        <Stack gap={12}>
          {trip ? (
            <Text size="13px" lh="18px" c="dimmed">
              {tripLabel(trip)}
            </Text>
          ) : (
            <select
              className={classes.Scope}
              aria-label="Область выгрузки"
              disabled={download.isPending}
              value={tripId}
              onChange={(event) => {
                setTripId(event.target.value);
                download.reset();
              }}
            >
              <option value="">Весь прогон · {runId}</option>
              {assignments.map((item) => (
                <option key={item.run_trip_id} value={item.run_trip_id}>
                  {tripLabel(item)}
                </option>
              ))}
            </select>
          )}
          <fieldset className={classes.Choices} disabled={download.isPending}>
            <legend>Состав файла</legend>
            {datasets.map((item) => (
              <label key={item.value} className={classes.Option}>
                <input
                  type="radio"
                  name="export-dataset"
                  checked={dataset === item.value}
                  onChange={() => {
                    setDataset(item.value);
                    download.reset();
                  }}
                />
                <span className={classes.Icon}>
                  <img src={dataset === item.value ? check : minus} alt="" />
                </span>
                <span>
                  <Text component="span" display="block" size="sm" fw={500}>
                    {item.label}
                  </Text>
                  <Text
                    component="span"
                    display="block"
                    size="12px"
                    lh="17px"
                    c="dimmed"
                  >
                    {item.description}
                  </Text>
                </span>
              </label>
            ))}
          </fieldset>
          <fieldset className={classes.Choices} disabled={download.isPending}>
            <legend>Формат</legend>
            <Group gap={8}>
              {(["csv", "json"] as const).map((value) => (
                <label key={value} className={classes.Format}>
                  <input
                    type="radio"
                    name="export-format"
                    checked={format === value}
                    onChange={() => {
                      setFormat(value);
                      download.reset();
                    }}
                  />
                  {value.toUpperCase()}
                </label>
              ))}
            </Group>
          </fieldset>
          <Text size="13px" lh="18px" c="dimmed">
            В записях сохраняются идентификаторы прогона, рейса и автобуса.
          </Text>
          {download.isError && (
            <Alert color="red" role="alert">
              {download.error.message}
            </Alert>
          )}
          {download.isSuccess && (
            <Text role="status" size="sm">
              Файл {download.data} передан для скачивания.
            </Text>
          )}
          <Group justify="end" gap={8} className={classes.Actions}>
            <Button
              variant="default"
              onClick={close}
              disabled={download.isPending}
            >
              {download.isSuccess ? "Готово" : "Отмена"}
            </Button>
            <Button
              loading={download.isPending}
              onClick={() =>
                download.mutate({
                  runId,
                  runTripId: tripId || undefined,
                  dataset,
                  format,
                })
              }
            >
              Скачать {format.toUpperCase()}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
