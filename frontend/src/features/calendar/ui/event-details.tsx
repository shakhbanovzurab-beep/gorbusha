"use client";

import { Bell, CalendarClock, Flag, Link2, Pencil, Repeat2, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Link } from "@/lib/navigation";

import { eventColor, type CalendarEvent } from "../domain/calendar-event";

type CalendarT = ReturnType<typeof useTranslations<"calendar">>;

const LINK_LABEL = {
  room: "form.link_room",
  meeting: "form.link_meeting",
  task: "form.link_task",
  order: "form.link_order",
  supplier: "form.link_supplier",
  store: "form.link_store",
  user: "form.link_user",
  note: "form.link_note",
  event: "form.link_event",
} as const;

/** The reminder as a person says it: an hour, a day, or a number of minutes. */
function reminderText(minutes: number, t: CalendarT) {
  if (minutes === 60) return t("form.reminderHour");
  if (minutes === 1440) return t("form.reminderDay");
  return t("form.reminderMinutes", { minutes: String(minutes) });
}

/** The event card: what it is, what it points at, and what one may do with it. */
export function EventDetails({
  event,
  onEdit,
  onDelete,
  onClose,
}: {
  event: CalendarEvent;
  onEdit: () => void;
  onDelete: () => void;
  onClose: () => void;
}) {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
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
    <div className="flex min-w-0 flex-col gap-4 overflow-x-hidden">
      <div className="h-1.5 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
      <DialogHeader>
        <DialogTitle className="pe-6 text-lg break-words" dir="auto">{event.title}</DialogTitle>
      </DialogHeader>
      {event.description ? (
        <p className="whitespace-pre-wrap break-words text-muted-foreground text-sm" dir="auto">{event.description}</p>
      ) : null}
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-3 text-sm">
        <dt className="flex items-center gap-2 text-muted-foreground">
          <CalendarClock className="size-4" />{t("details.when")}
        </dt>
        <dd className="min-w-0 break-words">
          {start}
          {event.allDay ? ` · ${t("details.allDay")}` : ""}
        </dd>
        <dt className="flex items-center gap-2 text-muted-foreground">
          <Flag className="size-4" />{t("form.priority")}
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
          <Bell className="size-4" />{t("form.reminder")}
        </dt>
        <dd className="min-w-0 break-words">{event.reminders[0] ? reminderText(event.reminders[0], t) : t("details.none")}</dd>
        <dt className="flex items-center gap-2 text-muted-foreground">
          <Repeat2 className="size-4" />{t("form.recurrence")}
        </dt>
        <dd className="min-w-0 break-words">{frequency}</dd>
      </dl>
      {event.link ? (
        <div className="flex items-center gap-2 rounded-lg border bg-muted/30 p-3">
          <Link2 className="size-4 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <p className="text-muted-foreground text-xs">{t("details.linked")}</p>
            <p className="truncate text-sm" dir="auto">
              {event.link.title ||
                t(LINK_LABEL[event.link.type as keyof typeof LINK_LABEL] ?? "details.linked")}
            </p>
          </div>
          <Button asChild size="sm" variant="outline">
            {event.link.url.startsWith("http") ? (
              <a href={event.link.url} target="_blank" rel="noreferrer">
                {common("actions.open")}
              </a>
            ) : (
              <Link href={event.link.url}>{common("actions.open")}</Link>
            )}
          </Button>
        </div>
      ) : null}
      <DialogFooter>
        <Button type="button" variant="destructive" onClick={onDelete}>
          <Trash2 />{common("actions.delete")}
        </Button>
        <Button type="button" variant="outline" onClick={onClose}>{common("actions.close")}</Button>
        <Button type="button" onClick={onEdit}><Pencil />{t("details.edit")}</Button>
      </DialogFooter>
    </div>
  );
}
