"use client";

import { useState } from "react";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { addHours, differenceInCalendarDays, startOfDay } from "date-fns";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { apiErrorDescription } from "@/lib/api/error-description";

import { calendarApi, type EventBody, type EventRow } from "../api/calendar-api";
import { type CalendarEvent, type EventSlot, shiftEvent } from "../domain/calendar-event";
import { useEventWhen } from "./use-event-when";

type EventNameRequest = {
  title: string;
  initial: string;
  submitLabel: string;
  onSubmit: (name: string) => void;
};

const listKey = ["calendar", "events"] as const;

/** The calendar's events from the account API, with the actions its menus offer. */
export function useCalendarEvents() {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
  const when = useEventWhen();
  const client = useQueryClient();
  const now = new Date();
  const from = new Date(now.getFullYear() - 1, 0, 1);
  const to = new Date(now.getFullYear() + 2, 0, 1);
  const query = useQuery({
    queryKey: listKey,
    queryFn: () => calendarApi.list(from, to),
  });
  const events = (query.data ?? []).map(eventOf);
  const [nameRequest, setNameRequest] = useState<EventNameRequest | null>(null);

  const fail = (error: unknown) => toast.error(t("saveFailed"), { description: apiErrorDescription(error) });
  const refresh = () => void client.invalidateQueries({ queryKey: listKey });

  const save = (event: CalendarEvent) => {
    void calendarApi.update(event.id, bodyOf(event)).then(refresh, fail);
  };
  const find = (id: string) => events.find((event) => event.id === id);
  const update = (id: string, patch: (event: CalendarEvent) => Partial<CalendarEvent>) => {
    const event = find(id);
    if (!event) return;
    save({ ...event, ...patch(event) });
  };

  const actions = {
    rename: (id: string) => {
      const event = find(id);
      if (!event) return;
      setNameRequest({
        title: t("renameTitle"),
        initial: event.title,
        submitLabel: common("actions.rename"),
        onSubmit: (title) => update(id, () => ({ title })),
      });
    },
    reschedule: (id: string, days: number) => update(id, (event) => shiftEvent(event, days)),
    moveToToday: (id: string) =>
      update(id, (event) => shiftEvent(event, differenceInCalendarDays(new Date(), event.start))),
    duplicate: (id: string) => {
      const event = find(id);
      if (!event) return;
      void calendarApi
        .create(bodyOf({ ...event, id: "", title: t("copyName", { title: event.title }) }))
        .then(refresh, fail);
    },
    copyDetails: (id: string) => {
      const event = find(id);
      if (!event) return;
      const details = t("details", { title: event.title, when: when.short(event.start, event.allDay) });
      navigator.clipboard.writeText(details).then(
        () => toast.success(t("detailsCopied")),
        () => toast.error(t("detailsCopyFailed")),
      );
    },
    remove: (id: string) => {
      const event = find(id);
      if (!event) return;
      void calendarApi.remove(id).then(refresh, fail);
      toast(t("deleted", { title: event.title }), {
        action: {
          label: common("actions.undo"),
          onClick: () => {
            void calendarApi.create(bodyOf(event)).then(refresh, fail);
          },
        },
      });
    },
    add: ({ date, allDay }: EventSlot) =>
      setNameRequest({
        title: t("newTitle", { when: when.short(date, allDay) }),
        initial: "",
        submitLabel: t("addEvent"),
        onSubmit: (title) => {
          const draft: Omit<CalendarEvent, "id"> = allDay
            ? { title, start: startOfDay(date), allDay: true }
            : { title, start: date, end: addHours(date, 1) };
          void calendarApi.create(bodyOf({ ...draft, id: "" })).then(refresh, fail);
        },
      }),
    applyChange: (id: string, { start, end, allDay }: { start: Date | null; end: Date | null; allDay: boolean }) => {
      if (start) update(id, () => ({ start, end: end ?? undefined, allDay }));
    },
  };

  return { events, find, actions, nameRequest, closeNameDialog: () => setNameRequest(null) };
}

function eventOf(row: EventRow): CalendarEvent {
  return {
    id: row.id,
    title: row.title,
    start: new Date(row.starts_at),
    end: row.ends_at ? new Date(row.ends_at) : undefined,
    allDay: row.all_day,
    groupId: row.group_id ?? undefined,
    display: row.display,
  };
}

function bodyOf(event: CalendarEvent): EventBody {
  return {
    title: event.title,
    starts_at: event.start.toISOString(),
    ends_at: event.end ? event.end.toISOString() : null,
    all_day: event.allDay ?? false,
    description: "",
    display: event.display === "background" ? "background" : "auto",
    group_id: event.groupId ?? null,
  };
}

export type CalendarActions = ReturnType<typeof useCalendarEvents>["actions"];
