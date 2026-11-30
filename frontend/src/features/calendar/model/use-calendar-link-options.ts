"use client";

import { useQuery } from "@tanstack/react-query";

import { calendarApi } from "../api/calendar-api";

/** The platform objects the form may link, by type; a room is made on save, so it has none. */
export function useCalendarLinkOptions(type: string | null) {
  return useQuery({
    queryKey: ["calendar", "link-options", type],
    queryFn: () => calendarApi.linkOptions(type as string),
    enabled: type !== null && type !== "room",
    staleTime: 60_000,
  });
}
