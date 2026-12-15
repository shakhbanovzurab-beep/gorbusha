"use client";

import { useState } from "react";

import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Link } from "@/lib/navigation";

import { addDays, startOfDay } from "../../domain/day-timeline";
import { calendarHref, useDayEvents } from "../../model/side-queries";
import { DayTimeline } from "./day-timeline";
import { SidePanel } from "./side-panel";

/** День из календаря платформы рядом с почтой: те же события, что в разделе «Календарь». */
export function CalendarPanel() {
  const t = useTranslations("mailPanels.calendar");
  const format = useFormatter();
  const [day, setDay] = useState(() => startOfDay(new Date()));
  const events = useDayEvents(day);
  const title = format.dateTime(day, { weekday: "long", day: "numeric", month: "long" });

  return (
    <SidePanel title={title.charAt(0).toLocaleUpperCase() + title.slice(1)}>
      <div className="flex flex-col gap-3 border-b px-4 pb-3">
        <div className="flex items-center gap-1">
          <Button variant="secondary" size="sm" onClick={() => setDay(startOfDay(new Date()))}>
            {t("today")}
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => setDay((current) => addDays(current, -1))}
            aria-label={t("previous")}
            title={t("previous")}
          >
            <ChevronLeft className="rtl:-scale-x-100" />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => setDay((current) => addDays(current, 1))}
            aria-label={t("next")}
            title={t("next")}
          >
            <ChevronRight className="rtl:-scale-x-100" />
          </Button>
        </div>
        <Button variant="outline" className="w-full" asChild>
          <Link href={calendarHref()}>
            <CalendarDays data-icon="inline-start" />
            {t("open")}
          </Link>
        </Button>
        {events.isSuccess && events.data.length === 0 ? (
          <p className="text-muted-foreground text-sm" aria-live="polite">
            {t("empty")}
          </p>
        ) : null}
      </div>
      {events.isPending ? (
        <div className="flex flex-col gap-3 p-4" aria-busy="true">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-2/3" />
        </div>
      ) : null}
      {events.isError ? <p className="p-4 text-destructive text-sm">{t("error")}</p> : null}
      {events.isSuccess ? <DayTimeline day={day} events={events.data} /> : null}
    </SidePanel>
  );
}
