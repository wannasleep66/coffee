import { useMutation } from "@tanstack/react-query";
import { fetchClient } from "@/shared/api/instance";

const paths = {
  gps: "/api/runs/{run_id}/datasets/gps",
  "reference-events": "/api/runs/{run_id}/datasets/reference-events",
  "detected-events": "/api/runs/{run_id}/datasets/detected-events",
} as const;

export type Dataset = keyof typeof paths;
export type ExportFormat = "csv" | "json";

type ExportSelection = {
  runId: string;
  runTripId?: string;
  dataset: Dataset;
  format: ExportFormat;
};

export function useRunExport() {
  return useMutation({
    networkMode: "always",
    mutationFn: async ({
      runId,
      runTripId,
      dataset,
      format,
    }: ExportSelection) => {
      const mime = format === "csv" ? "text/csv" : "application/json";
      const { data, response } = await fetchClient.GET(paths[dataset], {
        params: { path: { run_id: runId }, query: { run_trip_id: runTripId } },
        headers: { Accept: mime },
        parseAs: "blob",
      });
      if (
        !response.ok ||
        !data ||
        response.headers.get("Content-Type")?.split(";")[0] !== mime
      ) {
        throw new Error(
          response.status === 404
            ? "Прогон или рейс не найден."
            : "Не удалось выгрузить данные.",
        );
      }
      const filename = `${dataset}.${format}`;
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return filename;
    },
  });
}
