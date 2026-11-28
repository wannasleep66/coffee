import { z } from "zod";
import { assignmentProblem, type Assignment } from "./settings";

const id = z
  .string()
  .trim()
  .min(1)
  .refine((value) => !value.includes("\0"));
const assignments = z
  .array(
    z.strictObject({
      bus_id: id,
      trip_id: id,
      plan_version: id.optional(),
    }),
  )
  .min(1);
const fileFormat = z.union([
  assignments,
  z.object({ assignments }).transform((file) => file.assignments),
]);

export function importAssignments(
  contents: string,
  trips: readonly Pick<Assignment, "trip_id" | "plan_version">[],
  existing: Assignment[],
): Assignment[] {
  let data: unknown;
  try {
    data = JSON.parse(contents);
  } catch {
    throw new Error("Не удалось прочитать JSON. Проверьте синтаксис файла.");
  }
  const parsed = fileFormat.safeParse(data);
  if (!parsed.success)
    throw new Error(
      "Нужен массив назначений с полями bus_id, trip_id и необязательным plan_version.",
    );
  const imported = parsed.data.map(({ bus_id, trip_id, plan_version }) => {
    const trip = trips.find(
      (t) =>
        t.trip_id === trip_id &&
        (!plan_version || t.plan_version === plan_version),
    );
    if (!trip)
      throw new Error(
        "В каталоге нет рейса " +
          trip_id +
          (plan_version ? " версии " + plan_version : "") +
          ".",
      );
    return {
      bus_id,
      trip_id,
      plan_version: trip.plan_version,
      repeat_forever: false,
    };
  });
  const problem = assignmentProblem([...existing, ...imported]);
  if (problem) throw new Error(problem);
  return imported;
}
