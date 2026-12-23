import { addDays } from "date-fns";

export type EventPriority = "none" | "low" | "medium" | "high";

export type EventRecurrence = {
  frequency: "daily" | "weekly" | "monthly" | "yearly";
  interval: number;
  until?: Date;
  count?: number;
};

/** A category the account made: its name and the colour its events show. */
export type CalendarCategory = {
  id: string;
  name: string;
  color: string;
  position?: number;
};

export type CalendarLink = {
  type: string;
  id: string;
  title: string;
  url: string;
};

export type CalendarEvent = {
  /** The occurrence shown in FullCalendar; unique even for a recurring series. */
  id: string;
  /** The row the API edits and deletes; absent for a single event. */
  seriesId?: string;
  title: string;
  description: string;
  start: Date;
  end?: Date;
  allDay?: boolean;
  groupId?: string;
  display?: string;
  color?: string | null;
  categoryId?: string | null;
  categoryName?: string | null;
  categoryColor?: string | null;
  priority: EventPriority;
  reminders: number[];
  recurrence?: EventRecurrence | null;
  linkedType?: string | null;
  linkedId?: string | null;
  linkTitle?: string | null;
  link?: CalendarLink | null;
};

/** What the event form edits; the API builds the rest from it. */
export type EventDraft = Omit<CalendarEvent, "id" | "seriesId" | "categoryName" | "categoryColor" | "link">;

/** Where a new event goes: a whole day, or a chosen start and end in the grid; `meeting` asks for a video room. */
export type EventSlot = { date: Date; end?: Date; allDay: boolean; meeting?: boolean };

/** The same event moved by whole days, keeping its length. */
export const shiftEvent = (event: CalendarEvent, days: number): CalendarEvent => ({
  ...event,
  start: addDays(event.start, days),
  end: event.end ? addDays(event.end, days) : undefined,
});

/** The event's own colour, then its category's, then the platform accent. */
export const eventColor = (event: CalendarEvent): string => event.color ?? event.categoryColor ?? "var(--primary)";

/** Black or white text that reads on a hex colour. */
export const contrastOn = (color: string): string => {
  const match = /^#([0-9a-f]{6})$/i.exec(color);
  if (!match) return "var(--primary-foreground)";
  const value = Number.parseInt(match[1]!, 16);
  const red = (value >> 16) & 255;
  const green = (value >> 8) & 255;
  const blue = value & 255;
  return 0.299 * red + 0.587 * green + 0.114 * blue > 160 ? "#111827" : "#ffffff";
};
