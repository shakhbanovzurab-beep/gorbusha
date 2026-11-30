"use client";

import { Bell, CalendarClock, Flag, Repeat2 } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { type CalendarEvent, eventColor } from "../domain/calendar-event";

type CalendarT = ReturnType<typeof useTranslations<"calendar">>;

/** The reminder as a person says it: an hour, a day, or a number of minutes. */
function reminderText(minutes: number, t: CalendarT) {
  if (minutes === 60) return t("form.reminderHour");
  if (minutes === 1440) return t("form.reminderDay");
  return t("form.reminderMinutes", { minutes: String(minutes) });
}

/** When the event happens, how important it is and whether it repeats. */
export function EventFacts({ event }: { event: CalendarEvent }) {
  const t = useTranslations("calendar");
  const priorities = useTranslations("kanban");
  const format = useFormatter();
  const color = eventColor(event);
  const day = { day: "numeric", month: "long", year: "numeric" } as const;
  const clock = { hour: "2-digit", minute: "2-digit" } as const;
  const start = event.allDay
    ? format.dateTime(event.start, day)
    : event.end
      ? `${format.dateTime(event.start, { ...day, ...clock })} — ${format.dateTime(event.end, clock)}`
      : format.dateTime(event.start, { ...day, ...clock });
  const frequency = event.recurrence
    ? `${t(`form.${event.recurrence.frequency}`)}${
        event.recurrence.interval > 1 ? ` · ${event.recurrence.interval}` : ""
      }`
    : t("details.none");

  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-3 text-sm">
      <dt className="flex items-center gap-2 text-muted-foreground">
        <CalendarClock className="size-4" />
        {t("details.when")}
      </dt>
      <dd className="min-w-0 break-words">
        {start}
        {event.allDay ? ` · ${t("details.allDay")}` : ""}
      </dd>
      <dt className="flex items-center gap-2 text-muted-foreground">
        <Flag className="size-4" />
        {t("form.priority")}
      </dt>
      <dd className="min-w-0 break-words">{priorities(`priority.${event.priority}`)}</dd>
      {event.categoryName ? (
        <>
          <dt className="flex items-center gap-2 text-muted-foreground">
            <span className="size-2.5 rounded-full" style={{ backgroundColor: event.categoryColor ?? color }} />
            {t("form.category")}
          </dt>
          <dd className="min-w-0 break-words">{event.categoryName}</dd>
        </>
      ) : null}
      <dt className="flex items-center gap-2 text-muted-foreground">
        <Bell className="size-4" />
        {t("form.reminder")}
      </dt>
      <dd className="min-w-0 break-words">
        {event.reminders[0] ? reminderText(event.reminders[0], t) : t("details.none")}
      </dd>
      <dt className="flex items-center gap-2 text-muted-foreground">
        <Repeat2 className="size-4" />
        {t("form.recurrence")}
      </dt>
      <dd className="min-w-0 break-words">{frequency}</dd>
    </dl>
  );
}
