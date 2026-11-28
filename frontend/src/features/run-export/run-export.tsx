import {
  Alert,
  Button,
  CloseIcon,
  Group,
  Modal,
  Select,
  Stack,
  Text,
} from "@mantine/core";
import { useState } from "react";
import { check, minus } from "./assets";
import classes from "./run-export.module.css";
import {
  useRunExport,
  type Dataset,
  type ExportFormat,
} from "./use-run-export";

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

export function RunExport({
  runId,
  label = "Выгрузка данных",
}: {
  runId: string;
  label?: string;
}) {
  const [opened, setOpened] = useState(false);
  const [dataset, setDataset] = useState<Dataset>("gps");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const download = useRunExport();
  function open() {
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
        {label}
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
          "aria-label": "Закрыть окно выгрузки",
          disabled: download.isPending,
          icon: <CloseIcon size="18" />,
        }}
        title="Выгрузка данных"
      >
        <Stack gap={12}>
          <Text size="sm" c="dimmed">
            Все рейсы прогона
          </Text>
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
          <Select
            label="Формат"
            value={format}
            allowDeselect={false}
            data={[
              { value: "csv", label: "CSV" },
              { value: "json", label: "JSON" },
            ]}
            disabled={download.isPending}
            onChange={(value) => {
              if (value === "csv" || value === "json") {
                setFormat(value);
                download.reset();
              }
            }}
          />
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
