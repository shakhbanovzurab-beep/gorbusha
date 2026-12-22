"use client";

import type { CalendarController, DatesSetInfo, EventChangeInfo } from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import interactionPlugin from "@fullcalendar/react/interaction";
import listPlugin from "@fullcalendar/react/list";
import multiMonthPlugin from "@fullcalendar/react/multimonth";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import { XIcon } from "lucide-react";

import { EventCalendarViews } from "@/components/calendar/event-calendar-views";
import { useDirection } from "@/components/ui/direction";
import { useIsMobile } from "@/hooks/use-mobile";

import { type CalendarEvent, contrastOn, type EventSlot, eventColor } from "../domain/calendar-event";
import { EVENT_ID_ATTRIBUTE } from "./calendar-context-menu";
import { VIEWS } from "./calendar-views";
import { useCalendarLocale } from "./use-calendar-locale";

const plugins = [dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin, multiMonthPlugin];

type CalendarViewProps = {
  controller: CalendarController;
  events: CalendarEvent[];
  onEventChange: (info: EventChangeInfo) => void;
  onEventClick: (event: CalendarEvent) => void;
  onSelectSlot: (slot: EventSlot) => void;
  onDatesSet: (info: DatesSetInfo) => void;
};

/**
 * FullCalendar in the interface language and direction: in right-to-left languages days run from the right,
 * and the toolbar's previous/next arrows mirror with it. Suspends while a language's locale first loads.
 */
export function CalendarView({
  controller,
  events,
  onEventChange,
  onEventClick,
  onSelectSlot,
  onDatesSet,
}: CalendarViewProps) {
  const locale = useCalendarLocale();
  const direction = useDirection();
  const phone = useIsMobile();
  return (
    <EventCalendarViews
      // На телефоне календарь занимает экран под своей панелью: недели видны целиком, а часы листаются внутри.
      height={phone ? "max(24rem, calc(var(--panel-screen) - 10rem))" : undefined}
      controller={controller}
      initialView={VIEWS[0]}
      plugins={plugins}
      locale={locale}
      direction={direction}
      popoverCloseContent={() => <XIcon className="size-5 text-muted-foreground group-hover:text-foreground" />}
      events={events.map((event) => {
        const color = eventColor(event);
        return {
          id: event.id,
          title: event.title,
          start: event.start,
          end: event.end,
          allDay: event.allDay,
          display: event.display === "background" ? "background" : "auto",
          color,
          contrastColor: contrastOn(color),
        };
      })}
      editable
      selectable
      dateClick={(info) => onSelectSlot({ date: info.date, allDay: info.allDay })}
      select={(info) => onSelectSlot({ date: info.start, end: info.end, allDay: info.allDay })}
      eventDidMount={(info) => info.el.setAttribute(EVENT_ID_ATTRIBUTE, info.event.id)}
      eventClick={(info) => {
        const event = events.find((item) => item.id === info.event.id);
        if (event) onEventClick(event);
      }}
      eventChange={onEventChange}
      nowIndicator
      datesSet={onDatesSet}
    />
  );
}
