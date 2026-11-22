import { setDate, setHours, setMinutes, startOfMonth } from "date-fns";

import type { CalendarEvent } from "../domain/calendar-event";

/* The shop platform's calendar: orders, deliveries and meetings with suppliers around the current month. */

const monthStart = startOfMonth(new Date());
const d = (day: number) => setDate(monthStart, day);
const dt = (day: number, hour: number, min = 0) => setMinutes(setHours(setDate(monthStart, day), hour), min);

type DemoEvent = Omit<CalendarEvent, "id">;

const event = (title: string, start: Date, fields: Omit<DemoEvent, "title" | "start"> = {}): DemoEvent => ({
  title,
  start,
  ...fields,
});

export const storeDemoEvents: DemoEvent[] = [
  event("Заказ у ТехноЛайн", dt(3, 10), { end: dt(3, 11) }),
  event("Приёмка партии Global Devices", dt(6, 12), { end: dt(6, 13, 30) }),
  event("Оплата счетов поставщиков", d(10), { allDay: true }),
  event("Сверка остатков", dt(12, 9), { end: dt(12, 10) }),
  event("Встреча с Global Devices", dt(15, 15), { end: dt(15, 16) }),
  event("Инвентаризация витрины", d(20), { allDay: true }),
  event("Заказ Samsung у Смирнова", dt(24, 11), { end: dt(24, 12) }),
  event("Итоги месяца с поставщиками", dt(28, 16), { end: dt(28, 17) }),
];
