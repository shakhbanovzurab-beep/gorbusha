"use client";

import { Suspense, useEffect, useRef, useState } from "react";

import { useCalendarController } from "@fullcalendar/react";
import { addHours, differenceInCalendarDays, endOfMonth, startOfHour, startOfMonth } from "date-fns";
import { useFormatter, useTranslations } from "use-intl";

import { NameDialog } from "@/components/name-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { usePathname, useRouter, useSearchParams } from "@/lib/navigation";

import { asksNewMeeting } from "../domain/calendar-links";
import { useCalendarEvents } from "../model/use-calendar-events";
import { CalendarContextMenu } from "./calendar-context-menu";
import { CalendarToolbar } from "./calendar-toolbar";
import { CalendarView } from "./calendar-view";
import { EventDialog } from "./event-dialog";

const nextHour = () => startOfHour(addHours(new Date(), 1));

function CalendarLoading() {
  const t = useTranslations("calendar");
  return (
    <div className="p-4">
      <Skeleton className="h-150 w-full" />
      <span className="sr-only">{t("loading")}</span>
    </div>
  );
}

export function Calendar() {
  const format = useFormatter();
  const controller = useCalendarController();
  const params = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const {
    events,
    categories,
    find,
    loadRange,
    actions,
    editor,
    detail,
    save,
    closeEditor,
    closeDetail,
    nameRequest,
    closeNameDialog,
  } = useCalendarEvents();
  const [range, setRange] = useState<{ start: Date; end: Date } | null>(null);
  const [category, setCategory] = useState("all");
  const opened = useRef<string | null>(null);
  const wanted = params.get("event");
  const visibleEvents = category === "all" ? events : events.filter((event) => event.categoryId === category);
  const eventCount = range
    ? visibleEvents.filter((event) => event.start >= range.start && event.start < range.end).length
    : 0;
  useEffect(() => {
    if (!wanted || opened.current === wanted) return;
    const event = events.find((item) => item.seriesId === wanted || item.id === wanted);
    if (!event) return;
    opened.current = wanted;
    actions.open(event);
  }, [actions, events, wanted]);
  // «Запланировать» из раздела встреч: форма события сразу с видеовстречей; адрес очищается, чтобы не открыть её снова.
  const planning = asksNewMeeting(params);
  useEffect(() => {
    if (!planning) return;
    actions.add({ date: nextHour(), allDay: false, meeting: true });
    router.replace(pathname, { scroll: false });
  }, [actions, pathname, planning, router]);
  // Until FullCalendar reports its period (in its own locale), the current month stands in.
  const [dateInfo, setDateInfo] = useState(() => {
    const now = new Date();
    return {
      title: format.dateTime(now, { month: "long", year: "numeric" }),
      days: differenceInCalendarDays(endOfMonth(now), startOfMonth(now)) + 1,
    };
  });

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <CalendarToolbar
        controller={controller}
        title={dateInfo.title}
        days={dateInfo.days}
        eventCount={eventCount}
        categories={categories}
        category={category}
        onCategoryChange={setCategory}
        onAdd={() => actions.add({ date: nextHour(), allDay: false })}
      />

      <CalendarContextMenu
        find={find}
        actions={actions}
        openDay={(date, view) => {
          controller.gotoDate(date);
          controller.changeView(view);
        }}
      >
        <Suspense fallback={<CalendarLoading />}>
          <CalendarView
            controller={controller}
            events={visibleEvents}
            onEventChange={({ event }) =>
              actions.applyChange(event.id, { start: event.start, end: event.end, allDay: event.allDay })
            }
            onEventClick={actions.open}
            onSelectSlot={actions.add}
            onDatesSet={(info) => {
              setDateInfo({
                title: info.view.title,
                days: differenceInCalendarDays(info.view.currentEnd, info.view.currentStart),
              });
              setRange({ start: info.start, end: info.end });
              loadRange(info.start, info.end);
            }}
          />
        </Suspense>
      </CalendarContextMenu>
      <NameDialog request={nameRequest} onClose={closeNameDialog} />
      <EventDialog
        editor={editor}
        detail={detail}
        categories={categories}
        onCreateCategory={actions.createCategory}
        onSave={(draft) => save(draft, editor?.seriesId)}
        onCancel={editor ? closeEditor : closeDetail}
        onEdit={actions.edit}
        onDelete={(event) => actions.remove(event.id)}
      />
    </div>
  );
}
