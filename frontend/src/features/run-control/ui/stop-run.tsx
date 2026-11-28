import { Alert, Button, Group, Modal, Stack, Text } from "@mantine/core";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { rqClient } from "@/shared/api/instance";
import { useOnline } from "@/shared/model/use-online";
import { commandError } from "../model/command-error";

export function StopRun({
  runId,
  onStopped,
  variant = "light",
}: {
  runId: string;
  variant?: "light" | "default";
  onStopped?: () => void;
}) {
  const [opened, setOpened] = useState(false);
  const online = useOnline();
  const client = useQueryClient();
  const busy = useRef(false);
  const stop = rqClient.useMutation("patch", "/api/runs/{run_id}", {
    retry: false,
  });
  async function confirm() {
    if (busy.current || !online) return;
    busy.current = true;
    const params = { path: { run_id: runId } };
    try {
      const stopped = await stop.mutateAsync({
        params,
        body: { state: "stopped" },
      });
      const { queryKey } = rqClient.queryOptions("get", "/api/runs/{run_id}", {
        params,
      });
      await client.cancelQueries({ queryKey, exact: true });
      client.setQueryData(queryKey, stopped);
      setOpened(false);
      onStopped?.();
    } catch {
      await client.invalidateQueries({
        queryKey: ["get", "/api/runs/{run_id}", { params }],
      });
    } finally {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["get", "/api/runs"] }),
        client.invalidateQueries({ queryKey: ["running-runs"] }),
      ]);
      busy.current = false;
    }
  }
  return (
    <>
      <Button
        variant={variant}
        disabled={!online}
        onClick={() => {
          stop.reset();
          setOpened(true);
        }}
      >
        Завершить прогон
      </Button>
      <Modal
        size={500}
        radius={16}
        padding="lg"
        styles={{ title: { fontWeight: 700, fontSize: "1.25rem" } }}
        centered
        opened={opened}
        onClose={() => !busy.current && setOpened(false)}
        title={`Завершить прогон № ${runId}?`}
      >
        <Stack>
          <Text>
            Запись будет доступна в разделе «Прогоны». Черновик нового прогона
            сохранится.
          </Text>
          {stop.error && <Alert color="red">{commandError(stop.error)}</Alert>}
          <Group justify="end">
            <Button
              variant="default"
              disabled={stop.isPending}
              onClick={() => setOpened(false)}
            >
              Отмена
            </Button>
            <Button
              loading={stop.isPending}
              disabled={!online}
              onClick={() => void confirm()}
            >
              Завершить прогон
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
