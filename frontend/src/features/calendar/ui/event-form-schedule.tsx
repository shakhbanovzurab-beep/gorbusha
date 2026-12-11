"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import type { EventDraft } from "../domain/calendar-event";

const pad = (value: number) => String(value).padStart(2, "0");
const dateValue = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const timeValue = (date: Date) => `${pad(date.getHours())}:${pad(date.getMinutes())}`;
const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
const at = (day: string, time: string) => new Date(`${day}T${time}:00`);

/** When the event happens: all-day or timed, with both ends and their dates. */
export function EventFormSchedule({
  draft,
  patch,
}: {
  draft: EventDraft;
  patch: (change: Partial<EventDraft>) => void;
}) {
  const t = useTranslations("calendar");
  const startDay = dateValue(draft.start);
  const endDay = draft.end ? dateValue(draft.end) : startDay;
  const startTime = timeValue(draft.start);
  const endTime = draft.end ? timeValue(draft.end) : "10:00";
  const start = (day: string, time: string) => patch({ start: at(day, time) });
  const end = (day: string, time: string) => patch({ end: at(day, time) });
  const allDay = (checked: boolean) =>
    patch({
      allDay: checked,
      start: checked ? startOfDay(draft.start) : draft.start,
      end: checked ? undefined : new Date(draft.start.getTime() + 3_600_000),
    });

  return (
    <>
      <div className="flex items-center justify-between rounded-lg border px-3 py-2">
        <Label htmlFor="event-all-day">{t("form.allDay")}</Label>
        <Switch id="event-all-day" checked={draft.allDay ?? false} onCheckedChange={allDay} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="start-day">{t("form.startDate")}</Label>
          <Input
            id="start-day"
            type="date"
            value={startDay}
            onChange={(event) => start(event.target.value, startTime)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="end-day">{t("form.endDate")}</Label>
          <Input
            id="end-day"
            type="date"
            value={endDay}
            disabled={draft.allDay}
            onChange={(event) => end(event.target.value, endTime)}
          />
        </div>
        {draft.allDay ? null : (
          <>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="start-time">{t("form.startTime")}</Label>
              <Input
                id="start-time"
                type="time"
                value={startTime}
                onChange={(event) => start(startDay, event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="end-time">{t("form.endTime")}</Label>
              <Input id="end-time" type="time" value={endTime} onChange={(event) => end(endDay, event.target.value)} />
            </div>
          </>
        )}
      </div>
    </>
  );
}
