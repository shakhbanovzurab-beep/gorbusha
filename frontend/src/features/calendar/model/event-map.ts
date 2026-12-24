import type { EventBody, EventRow } from "../api/calendar-api";
import type { CalendarEvent, EventDraft, EventPriority, EventRecurrence } from "../domain/calendar-event";

const PRIORITIES = new Set<EventPriority>(["none", "low", "medium", "high"]);

const recurrenceOf = (row: EventRow): EventRecurrence | null =>
  row.recurrence
    ? {
        frequency: row.recurrence.frequency as EventRecurrence["frequency"],
        interval: row.recurrence.interval,
        until: row.recurrence.until ? new Date(row.recurrence.until) : undefined,
        count: row.recurrence.count ?? undefined,
      }
    : null;

/** One API row as the grid or the card sees it; `occurrence` keeps a series' shown dates. */
export function eventOf(row: EventRow, occurrence?: CalendarEvent): CalendarEvent {
  return {
    id: occurrence?.id ?? row.occurrence_id,
    seriesId: row.series_id ?? occurrence?.seriesId,
    title: row.title,
    description: row.description,
    start: occurrence?.start ?? new Date(row.starts_at),
    end: occurrence?.end ?? (row.ends_at ? new Date(row.ends_at) : undefined),
    allDay: occurrence?.allDay ?? row.all_day,
    groupId: row.group_id ?? undefined,
    display: row.display,
    color: row.color,
    categoryId: row.category_id,
    categoryName: row.category_name,
    categoryColor: row.category_color,
    priority: PRIORITIES.has(row.priority as EventPriority) ? (row.priority as EventPriority) : "none",
    reminders: row.reminders,
    recurrence: recurrenceOf(row),
    linkedType: row.linked_type,
    linkedId: row.linked_id,
    linkTitle: row.link?.title ?? occurrence?.linkTitle ?? null,
    link: row.link
      ? {
          type: row.link.type,
          id: row.link.id,
          title: row.link.title,
          url: row.link.url,
        }
      : null,
  };
}

export function draftOf(event: CalendarEvent): EventDraft {
  return {
    title: event.title,
    description: event.description,
    start: event.start,
    end: event.end,
    allDay: event.allDay,
    groupId: event.groupId,
    display: event.display,
    color: event.color,
    categoryId: event.categoryId,
    priority: event.priority,
    reminders: event.reminders,
    recurrence: event.recurrence,
    linkedType: event.linkedType,
    linkedId: event.linkedId,
    linkTitle: event.linkTitle,
  };
}

/** Копия события: у копии встречи своя комната и своя ссылка — общую закрыло бы завершение любой из двух встреч. */
export function copyOf(event: CalendarEvent): EventDraft {
  const draft = draftOf(event);
  return draft.linkedType === "room" ? { ...draft, linkedId: null, linkTitle: null } : draft;
}

export function bodyOf(event: EventDraft): EventBody {
  return {
    title: event.title,
    starts_at: event.start.toISOString(),
    ends_at: event.end ? event.end.toISOString() : null,
    all_day: event.allDay ?? false,
    description: event.description,
    display: event.display === "background" ? "background" : "auto",
    group_id: event.groupId ?? null,
    color: event.color ?? null,
    category_id: event.categoryId ?? null,
    priority: event.priority,
    reminders: event.reminders,
    recurrence: event.recurrence
      ? {
          frequency: event.recurrence.frequency,
          interval: event.recurrence.interval,
          until: event.recurrence.until?.toISOString() ?? null,
          count: event.recurrence.count ?? null,
        }
      : null,
    linked_type: event.linkedType ?? null,
    linked_id: event.linkedId ?? null,
  };
}
