"use client";

import type { CalendarController } from "@fullcalendar/react";
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { CalendarCategory } from "../domain/calendar-event";
import { VIEWS } from "./calendar-views";

type CalendarToolbarProps = {
  controller: CalendarController;
  /** The visible period, already in the interface language ("June 2026"). */
  title: string;
  days: number;
  eventCount: number;
  categories: CalendarCategory[];
  category: string;
  onCategoryChange: (category: string) => void;
  onAdd: () => void;
};

/** The period on show with its counts, then the category filter, navigation, view switch and "Add event". */
export function CalendarToolbar({
  controller,
  title,
  days,
  eventCount,
  categories,
  category,
  onCategoryChange,
  onAdd,
}: CalendarToolbarProps) {
  const t = useTranslations("calendar");

  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 lg:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
        <div className="font-semibold text-lg leading-none">{title}</div>
        <p className="text-muted-foreground text-xs">{t("summary", { days, events: eventCount })}</p>
      </div>

      <div className="order-last col-span-2 flex min-w-0 items-center justify-between gap-1.5 sm:justify-center lg:order-none lg:col-span-1">
        <Select value={category} onValueChange={onCategoryChange}>
          <SelectTrigger
            className="w-auto min-w-0 border-0 bg-transparent shadow-none max-sm:px-1 sm:min-w-36"
            aria-label={t("calendars.label")}
          >
            <CalendarIcon />
            <SelectValue />
          </SelectTrigger>
          <SelectContent position="popper">
            <SelectGroup>
              <SelectItem value="all">{t("calendars.all")}</SelectItem>
              {categories.map((item) => (
                <SelectItem key={item.id} value={item.id}>
                  <span className="size-2 rounded-full" style={{ backgroundColor: item.color }} />
                  {item.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <ButtonGroup>
          <Button size="icon-sm" variant="ghost" onClick={() => controller.prev()} aria-label={t("previous")}>
            <ChevronLeft className="rtl:-scale-x-100" />
          </Button>
          <Button variant="ghost" onClick={() => controller.today()}>
            {t("today")}
          </Button>
          <Button size="icon-sm" variant="ghost" onClick={() => controller.next()} aria-label={t("next")}>
            <ChevronRight className="rtl:-scale-x-100" />
          </Button>
        </ButtonGroup>
        <Select value={controller.view?.type ?? VIEWS[0]} onValueChange={(value) => controller.changeView(value)}>
          <SelectTrigger className="border-0 bg-transparent shadow-none" aria-label={t("views.label")}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectGroup>
              {VIEWS.map((view) => (
                <SelectItem key={view} value={view}>
                  {t(`views.${view}`)}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      <div className="flex justify-end">
        <Button onClick={onAdd}>
          <Plus />
          <span className="max-sm:sr-only">{t("addEvent")}</span>
        </Button>
      </div>
    </div>
  );
}
