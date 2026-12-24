import { calendarApi, type EventRow } from "../api/calendar-api";
import { type CalendarEvent, type EventDraft, onSeries } from "../domain/calendar-event";
import { bodyOf, eventOf } from "./event-map";

/**
 * Сохраняет правку события под его же id. У повторяющегося события сетка показывает одно из повторений, а хранится
 * вся серия: её даты берутся с сервера и сдвигаются на столько, на сколько человек сдвинул показанное повторение.
 */
export async function changeEvent(event: CalendarEvent, draft: EventDraft): Promise<EventRow> {
  if (!event.seriesId) return calendarApi.update(event.id, bodyOf(draft));
  const stored = eventOf(await calendarApi.get(event.seriesId));
  return calendarApi.update(event.seriesId, bodyOf(onSeries(draft, event, stored)));
}
