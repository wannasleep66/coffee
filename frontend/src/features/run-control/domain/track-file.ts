import { z } from "zod";

// The multipart schema embeds the observation format in the binary file part.
const timestamp =
  /^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:[Zz]|[+-]\d{2}:\d{2})$/;
const observation = z.strictObject({
  observed_at: z
    .string()
    .regex(timestamp)
    .refine((value) => Number.isFinite(Date.parse(value))),
  coordinates: z.tuple([
    z.number().min(-180).max(180),
    z.number().min(-90).max(90),
  ]),
  speed_mps: z.number().nonnegative(),
  heading_deg: z.number().min(0).lt(360).nullable(),
});
const fieldHint: Record<string, string> = {
  observed_at: "Укажите время observed_at с часовым поясом.",
  coordinates:
    "Укажите coordinates в порядке [долгота, широта] в допустимых пределах.",
  speed_mps: "Укажите неотрицательную скорость speed_mps.",
  heading_deg: "Укажите heading_deg от 0 до 360 (не включая 360) или null.",
};

export async function trackFileProblem(file: File) {
  let contents: string;
  try {
    contents = new TextDecoder("utf-8", { fatal: true }).decode(
      await file.arrayBuffer(),
    );
  } catch {
    return "Не удалось прочитать файл как UTF-8.";
  }
  let points: unknown;
  try {
    points = JSON.parse(contents);
  } catch {
    return "Некорректный JSON. Выберите файл с JSON-массивом GPS-наблюдений.";
  }
  if (!Array.isArray(points) || !points.length)
    return "В файле нужен непустой массив GPS-наблюдений.";
  let previousTime = -Infinity;
  for (const [index, value] of points.entries()) {
    const point = observation.safeParse(value);
    const label = `Наблюдение № ${index + 1}.`;
    if (!point.success) {
      const issue = point.error.issues[0];
      return (
        label +
        " " +
        (fieldHint[String(issue.path[0])] ??
          "Нужен объект только с полями observed_at, coordinates, speed_mps и heading_deg.")
      );
    }
    const time = Date.parse(point.data.observed_at);
    if (time < previousTime)
      return label + " Время раньше предыдущего наблюдения.";
    previousTime = time;
  }
}
