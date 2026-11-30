"use client";

import { useEffect } from "react";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { calendarApi, type ReminderRow } from "../api/calendar-api";
import { useEventWhen } from "./use-event-when";

const remindersKey = ["calendar", "reminders"] as const;
const shown = new Set<string>();

/** Polls the account's due reminders, shows each once and acknowledges it. */
export function useCalendarReminders() {
  const t = useTranslations("calendar");
  const when = useEventWhen();
  const client = useQueryClient();
  const query = useQuery({
    queryKey: remindersKey,
    queryFn: calendarApi.reminders,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });
  useEffect(() => {
    const fresh = (query.data ?? []).filter((item: ReminderRow) => !shown.has(item.id));
    for (const item of fresh) {
      shown.add(item.id);
      toast(t("reminderToast", { title: item.title, when: when.short(new Date(item.starts_at)) }), {
        duration: 15_000,
      });
      void calendarApi.ackReminder(item.id).then(
        () =>
          client.setQueryData<ReminderRow[]>(remindersKey, (rows) =>
            (rows ?? []).filter((row) => row.id !== item.id),
          ),
        () => undefined,
      );
    }
  }, [client, query.data, t, when]);
}
