import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { portalRole } from "../api/mail-api";
import { sideApi } from "../api/side-api";
import { addDays, startOfDay } from "../domain/day-timeline";
import type { ContactOrder } from "../domain/types";
import { mailKeys } from "./queries";

/** Контакты переписки; при вводе поиска прежний список остаётся, пока не придёт новый. */
export const useContacts = (q: string, order: ContactOrder) =>
  useQuery({
    queryKey: [...mailKeys.all(), "contacts", q, order],
    queryFn: () => sideApi.contacts(q, order),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  });

/** События календаря платформы за выбранный день. */
export const useDayEvents = (day: Date) =>
  useQuery({
    // Под ключом календаря: его правки событий обновляют и эту панель.
    queryKey: ["calendar", "events", "mail-day", startOfDay(day).toISOString()],
    queryFn: () => sideApi.dayEvents(startOfDay(day), addDays(day, 1)),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  });

/** Страница календаря того кабинета, где открыта почта. */
export const calendarHref = () => (portalRole() === "store" ? "/store/calendar" : "/app/calendar");
