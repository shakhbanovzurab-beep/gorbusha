"use client";

import { useEffect, useRef, useState } from "react";

import { useFormatter } from "use-intl";

import { Link } from "@/lib/navigation";

import { type DayEvent, layOutDay, minutesOfDay, startOfDay } from "../../domain/day-timeline";
import { calendarHref } from "../../model/side-queries";

const HOUR = 48;
const HOURS = Array.from({ length: 24 }, (_, hour) => hour);

/** Часы дня с событиями календаря и линией «сейчас»; шкала открывается на текущем часе или на утре. */
export function DayTimeline({ day, events }: { day: Date; events: readonly DayEvent[] }) {
  const format = useFormatter();
  const scroller = useRef<HTMLDivElement>(null);
  const now = useNow();
  const isToday = startOfDay(now).getTime() === startOfDay(day).getTime();
  const nowMinutes = minutesOfDay(day, now);
  const { allDay, timed } = layOutDay(day, events);
  const dayKey = startOfDay(day).getTime();

  // Прокрутка — к текущему часу сегодня и к 8:00 в другой день, при каждой смене дня.
  useEffect(() => {
    const hour = startOfDay(new Date()).getTime() === dayKey ? new Date().getHours() - 1 : 8;
    scroller.current?.scrollTo({ top: Math.max(0, hour) * HOUR });
  }, [dayKey]);

  const time = (hour: number) => format.dateTime(new Date(2000, 0, 1, hour), { hour: "2-digit", minute: "2-digit" });
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {allDay.length > 0 ? (
        <ul className="flex flex-col gap-1 border-b px-4 py-2">
          {allDay.map((event) => (
            <li key={event.occurrence_id}>
              <Link
                href={calendarHref()}
                className="block truncate rounded-md bg-primary/10 px-2 py-1 text-primary text-sm hover:bg-primary/15"
              >
                {event.title}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <div className="relative ms-14 me-3" style={{ height: 24 * HOUR }}>
          {HOURS.map((hour) => (
            <div key={hour} className="absolute inset-x-0 border-t" style={{ top: hour * HOUR }}>
              <span className="absolute -start-12 -translate-y-1/2 bg-background px-1 text-muted-foreground text-xs tabular-nums">
                {time(hour)}
              </span>
            </div>
          ))}
          {timed.map(({ event, start, end, column, columns }) => (
            <Link
              key={event.occurrence_id}
              href={calendarHref()}
              className="absolute overflow-hidden rounded-md border-primary border-s-2 bg-primary/10 px-1.5 py-0.5 text-xs hover:bg-primary/15"
              style={{
                top: (start / 60) * HOUR,
                height: Math.max(((end - start) / 60) * HOUR - 2, 18),
                insetInlineStart: `${(column / columns) * 100}%`,
                width: `calc(${100 / columns}% - 4px)`,
              }}
            >
              <span className="block truncate font-medium">{event.title}</span>
              <span className="block truncate text-muted-foreground tabular-nums">
                {format.dateTime(new Date(event.starts_at), { hour: "2-digit", minute: "2-digit" })}
              </span>
            </Link>
          ))}
          {isToday ? (
            <div
              className="pointer-events-none absolute inset-x-0 border-primary border-t-2"
              style={{ top: (nowMinutes / 60) * HOUR }}
            >
              <span className="absolute -start-14 -translate-y-1/2 rounded bg-primary px-1 text-primary-foreground text-xs tabular-nums">
                {format.dateTime(now, { hour: "2-digit", minute: "2-digit" })}
              </span>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

/** Текущее время, обновляемое раз в минуту. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}
