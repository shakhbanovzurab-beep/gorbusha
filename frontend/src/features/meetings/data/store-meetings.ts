import { addHours, addMinutes } from "date-fns";

import type { Meeting } from "../domain/meeting";

/*
 * The shop's calls and meetings with suppliers. The screen reuses the meetings UI; only the sample data belongs
 * to the shop role. Times are relative to now, so the page always has something upcoming and something past.
 */

type Draft = Omit<Meeting, "start" | "end" | "recap" | "recording" | "location"> & {
  start: Date;
  minutes: number;
  location?: string;
};

const people = (...names: string[]) => names.map((name) => ({ name }));

const draft = (id: string, title: string, fields: Omit<Draft, "id" | "title">): Draft => ({ id, title, ...fields });

const scheduled = (now: Date): Draft[] => [
  draft("store-order-sync", "Сверка заказа ЗК-2048", {
    start: addMinutes(now, 95),
    minutes: 30,
    source: "google_meet",
    joinUrl: "https://meet.google.com/techno-order",
    participants: people("Игорь Лебедев", "Азамат Ибраимов"),
  }),
  draft("store-xiaomi-preorder", "Предзаказ Xiaomi и Redmi", {
    start: addHours(now, 26),
    minutes: 45,
    source: "zoom",
    joinUrl: "https://zoom.us/j/84213370042",
    participants: people("Игорь Лебедев", "Алексей Смирнов"),
  }),
  draft("store-global-delivery", "Приёмка партии Global Devices", {
    start: addHours(now, 72),
    minutes: 90,
    source: "in_person",
    joinUrl: null,
    location: "Москва, склад «ТехноМир», ул. Тверская, 18",
    participants: people("Игорь Лебедев", "Мария Ким"),
  }),
  draft("store-samsung-stock", "Новые поступления Samsung", {
    start: addHours(now, 120),
    minutes: 30,
    source: "google_meet",
    joinUrl: "https://meet.google.com/samsung-stock",
    participants: people("Игорь Лебедев", "Алексей Смирнов"),
  }),
  draft("store-monthly-techno", "Итоги месяца с ТехноЛайн", {
    start: addHours(now, -48),
    minutes: 45,
    source: "google_meet",
    joinUrl: "https://meet.google.com/techno-month",
    participants: people("Игорь Лебедев", "Азамат Ибраимов"),
  }),
  draft("store-onboarding", "Онбординг кабинета магазина", {
    start: addHours(now, -168),
    minutes: 60,
    source: "teams",
    joinUrl: "https://teams.microsoft.com/l/meetup-join/store-onboarding",
    participants: people("Игорь Лебедев", "Команда Gorbusha"),
  }),
];

export function demoStoreMeetings(now = new Date()): Meeting[] {
  return scheduled(now).map(({ start, minutes, location, ...meeting }) => ({
    ...meeting,
    start: start.toISOString(),
    end: addMinutes(start, minutes).toISOString(),
    location: location ?? null,
    recap: null,
    recording: null,
  }));
}
