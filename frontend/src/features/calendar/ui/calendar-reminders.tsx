"use client";

import { useCalendarReminders } from "../model/use-calendar-reminders";

/** Mounted with the cabinet so a due reminder reaches any page, not only the calendar. */
export function CalendarReminders() {
  useCalendarReminders();
  return null;
}
