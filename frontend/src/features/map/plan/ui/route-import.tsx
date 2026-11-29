import { Button, FileButton, Group, Text } from "@mantine/core";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { fetchClient, rqClient } from "@/shared/api/instance";

const problems: Record<string, string> = {
  catalog_conflict:
    "Идентификатор уже занят или координаты существующей остановки или узла отличаются.",
  invalid_direction_id: "Укажите идентификатор направления без косой черты.",
  invalid_stop_minutes:
    "В minutes укажите время от отправления для каждой остановки по порядку, начиная с нуля.",
  invalid_road_geometry: "Участку дороги нужны хотя бы две разные точки.",
  unknown_road_node: "В трассе есть узел, которого нет в nodes.",
  unknown_stop_node: "Для каждой остановки нужны координаты в nodes.",
  unknown_stop: "В направлении указана остановка, которой нет в stops.",
  stops_outside_plan:
    "Перечислите остановки в порядке движения по трассе plan.",
  invalid_route_plan:
    "Проверьте номер маршрута, расписание и непрерывность трассы.",
};

export function RouteImport({ onImported }: { onImported: () => void }) {
  const client = useQueryClient();
  const reset = useRef<() => void>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function upload(file: File | null) {
    if (!file) return;
    setPending(true);
    setMessage("");
    setError("");
    try {
      let source: string;
      try {
        source = await file.text();
      } catch {
        setError("Не удалось прочитать выбранный файл.");
        return;
      }
      let body;
      try {
        body = JSON.parse(source);
      } catch {
        setError("Файл содержит некорректный JSON.");
        return;
      }
      const { data, error, response } = await fetchClient.POST(
        "/api/routes/import",
        {
          body,
          bodySerializer: () => source,
          headers: { "Content-Type": "application/json" },
        },
      );
      if (!response.ok || !data) {
        if (response.status === 401) {
          setError(
            "Сессия истекла. Войдите в рабочий кабинет и повторите загрузку.",
          );
          return;
        }
        if (response.status === 404) {
          setError("Импорт маршрутов недоступен на сервере (HTTP 404).");
          return;
        }
        const problem = error && typeof error === "object" ? error : undefined;
        const issue =
          problem && "detail" in problem && Array.isArray(problem.detail)
            ? problem.detail[0]
            : undefined;
        const field = Array.isArray(issue?.loc)
          ? issue.loc.slice(1).join(".")
          : "";
        setError(
          (problem && "code" in problem && problems[problem.code]) ||
            (field
              ? "Проверьте поле " + field + " в JSON."
              : `Не удалось загрузить маршрут (HTTP ${response.status}).`),
        );
        return;
      }
      onImported();
      await client.invalidateQueries(
        rqClient.queryOptions("get", "/api/routes"),
      );
      setMessage("Маршрутов добавлено — " + data.length);
    } catch {
      setError(
        "Не удалось получить ответ сервера. Проверьте соединение и повторите загрузку.",
      );
    } finally {
      setPending(false);
      reset.current?.();
    }
  }

  return (
    <>
      <Group gap="sm">
        <FileButton
          accept=".json,application/json"
          resetRef={reset}
          onChange={upload}
        >
          {(props) => (
            <Button {...props} loading={pending}>
              Загрузить JSON
            </Button>
          )}
        </FileButton>
      </Group>
      {error && (
        <Text role="alert" size="sm" c="red">
          {error}
        </Text>
      )}
      {message && (
        <Text role="status" size="sm">
          {message}
        </Text>
      )}
    </>
  );
}
