"use client";

import { useState } from "react";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { addHours, differenceInCalendarDays, startOfDay } from "date-fns";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { apiErrorDescription } from "@/lib/api/error-description";
import { liveDomains } from "@/lib/api/query-domains";
import { copyText } from "@/lib/copy-text";

import { type CategoryRow, calendarApi } from "../api/calendar-api";
import { type CalendarEvent, type EventDraft, type EventSlot, shiftEvent } from "../domain/calendar-event";
import { changeEvent } from "./change-event";
import { bodyOf, copyOf, draftOf, eventOf } from "./event-map";
import { useEventWhen } from "./use-event-when";

type EventNameRequest = {
  title: string;
  initial: string;
  submitLabel: string;
  onSubmit: (name: string) => void;
};

/** Открытая форма: `event` — изменяемое событие, у нового его нет. */
export type EventEditor = { draft: EventDraft; event?: CalendarEvent };

const listKey = ["calendar", "events"] as const;
const categoriesKey = ["calendar", "categories"] as const;

const initialRange = () => {
  const now = new Date();
  return { from: new Date(now.getFullYear() - 1, 0, 1), to: new Date(now.getFullYear() + 2, 0, 1) };
};

/** The calendar's events, categories, form state and the actions its menus offer. */
export function useCalendarEvents() {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
  const when = useEventWhen();
  const client = useQueryClient();
  const [range, setRange] = useState(initialRange);
  const query = useQuery({
    queryKey: [...listKey, range.from.toISOString(), range.to.toISOString()],
    queryFn: () => calendarApi.list(range.from, range.to),
    placeholderData: keepPreviousData,
    meta: liveDomains("calendar"),
  });
  const categoriesQuery = useQuery({
    queryKey: categoriesKey,
    queryFn: calendarApi.categories,
    meta: liveDomains("calendar"),
  });
  const events = (query.data ?? []).map((row) => eventOf(row));
  const categories: CategoryRow[] = categoriesQuery.data ?? [];
  const [nameRequest, setNameRequest] = useState<EventNameRequest | null>(null);
  const [editor, setEditor] = useState<EventEditor | null>(null);
  const [detail, setDetail] = useState<CalendarEvent | null>(null);

  const fail = (error: unknown) => toast.error(t("saveFailed"), { description: apiErrorDescription(error) });
  const refresh = () => void client.invalidateQueries({ queryKey: listKey });
  const loadRange = (start: Date, end: Date) =>
    setRange((current) =>
      current.from.getTime() === start.getTime() && current.to.getTime() === end.getTime()
        ? current
        : { from: start, to: end },
    );

  const save = (draft: EventDraft, edited?: CalendarEvent): Promise<void> => {
    const request = edited ? changeEvent(edited, draft) : calendarApi.create(bodyOf(draft));
    return request.then(
      (row) => {
        setEditor(null);
        // Комнату открыло сохранение: карточка события сразу показывает ссылку, которую пора отправить участникам.
        if (draft.linkedType === "room" && !draft.linkedId) setDetail(eventOf(row));
        refresh();
        toast.success(t(edited ? "updated" : "created"));
      },
      (error: unknown) => {
        fail(error);
        throw error;
      },
    );
  };
  const find = (id: string) => events.find((event) => event.id === id);
  const update = (id: string, patch: (event: CalendarEvent) => Partial<CalendarEvent>) => {
    const event = find(id);
    if (!event) return;
    void changeEvent(event, draftOf({ ...event, ...patch(event) })).then(refresh, fail);
  };
  const open = (event: CalendarEvent) => {
    setDetail(event);
    void calendarApi
      .get(event.seriesId ?? event.id)
      .then((row) => setDetail(eventOf(row, event)))
      .catch(() => undefined);
  };

  const actions = {
    open,
    edit: (event: CalendarEvent) => {
      setDetail(null);
      setEditor({ draft: draftOf(event), event });
    },
    rename: (id: string) => {
      const event = find(id);
      if (!event) return;
      setNameRequest({
        title: t("renameTitle"),
        initial: event.title,
        submitLabel: common("actions.rename"),
        onSubmit: (title) => update(id, () => ({ title })),
      }); // fmt: skip
    },
    reschedule: (id: string, days: number) => update(id, (event) => shiftEvent(event, days)),
    moveToToday: (id: string) =>
      update(id, (event) => shiftEvent(event, differenceInCalendarDays(new Date(), event.start))),
    duplicate: (id: string) => {
      const event = find(id);
      if (!event) return;
      void calendarApi
        .create(bodyOf({ ...copyOf(event), title: t("copyName", { title: event.title }) }))
        .then(refresh, fail);
    },
    copyDetails: (id: string) => {
      const event = find(id);
      if (!event) return;
      const details = t("copyText", { title: event.title, when: when.short(event.start, event.allDay) });
      copyText(details).then(
        () => toast.success(t("detailsCopied")),
        () => toast.error(t("detailsCopyFailed")),
      );
    },
    remove: (id: string) => {
      const event = find(id);
      if (!event) return;
      void calendarApi.remove(event.seriesId ?? event.id).then(() => {
        setDetail(null);
        refresh();
      }, fail);
      toast(t("deleted", { title: event.title }), {
        action: {
          label: common("actions.undo"),
          onClick: () => void calendarApi.create(bodyOf(draftOf(event))).then(refresh, fail),
        },
      });
    },
    add: ({ date, end, allDay, meeting = false }: EventSlot) =>
      setEditor({
        draft: {
          title: "",
          description: "",
          start: allDay ? startOfDay(date) : date,
          end: allDay ? undefined : (end ?? addHours(date, 1)),
          allDay,
          priority: "none",
          reminders: [],
          recurrence: null,
          color: null,
          categoryId: null,
          linkedType: meeting ? "room" : null,
          linkedId: null,
        },
      }), // fmt: skip
    applyChange: (id: string, { start, end, allDay }: { start: Date | null; end: Date | null; allDay: boolean }) => {
      if (start) update(id, () => ({ start, end: end ?? undefined, allDay }));
    },
    createCategory: (name: string, color: string) =>
      calendarApi.createCategory({ name, color }).then((row) => {
        void client.invalidateQueries({ queryKey: categoriesKey });
        return row;
      }),
  };

  return {
    events,
    categories,
    find,
    loadRange,
    actions,
    editor,
    detail,
    save,
    closeEditor: () => setEditor(null),
    closeDetail: () => setDetail(null),
    nameRequest,
    closeNameDialog: () => setNameRequest(null),
  };
}

export type CalendarActions = ReturnType<typeof useCalendarEvents>["actions"];
