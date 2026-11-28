import type { Bus } from "../../domain/live-run";

export const connection = {
  online: "GPS на связи",
  waiting: "Ожидаем GPS",
  lost: "GPS потерян",
  finished: "Рейс завершён",
};
export const tripState = {
  scheduled: "Запланирован",
  running: "На линии",
  completed: "Завершён",
  interrupted: "Прерван",
  failed: "Ошибка рейса",
};
export const speed = (bus: Bus) =>
  bus.last_point
    ? Math.round(bus.last_point.speed_mps * 3.6) + " км/ч"
    : "Скорость неизвестна";
