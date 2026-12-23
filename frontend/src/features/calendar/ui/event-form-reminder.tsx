"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

import type { EventDraft } from "../domain/calendar-event";

const PRESETS = [5, 15, 30, 60, 1440] as const;
const REMINDER_LABEL = {
  5: "form.reminderFive",
  15: "form.reminderFifteen",
  30: "form.reminderThirty",
  60: "form.reminderHour",
  1440: "form.reminderDay",
} as const;

/** Когда напомнить о событии: готовый интервал или своё число минут. */
export function EventFormReminder({
  draft,
  patch,
}: {
  draft: EventDraft;
  patch: (change: Partial<EventDraft>) => void;
}) {
  const t = useTranslations("calendar");
  const first = draft.reminders[0];
  const [custom, setCustom] = useState(first && !PRESETS.includes(first as 5) ? first : 15);
  const [customMode, setCustomMode] = useState(first !== undefined && !PRESETS.includes(first as 5));
  const mode = first === undefined ? "none" : customMode ? "custom" : String(first);

  const setMode = (value: string) => {
    if (value === "none") {
      setCustomMode(false);
      return patch({ reminders: [] });
    }
    setCustomMode(value === "custom");
    patch({ reminders: [value === "custom" ? custom : Number(value)] });
  };
  const setReminder = (minutes: number) => {
    setCustom(minutes);
    patch({ reminders: [minutes] });
  };

  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor="event-reminder">{t("form.reminder")}</Label>
      <div className="flex gap-1.5">
        <NativeSelect
          id="event-reminder"
          className="w-full"
          value={mode}
          onChange={(event) => setMode(event.target.value)}
        >
          <NativeSelectOption value="none">{t("form.noReminder")}</NativeSelectOption>
          {PRESETS.map((minutes) => (
            <NativeSelectOption key={minutes} value={String(minutes)}>
              {t(REMINDER_LABEL[minutes])}
            </NativeSelectOption>
          ))}
          <NativeSelectOption value="custom">{t("form.reminderCustom")}</NativeSelectOption>
        </NativeSelect>
        {mode === "custom" ? (
          <Input
            type="number"
            min={1}
            max={10080}
            aria-label={t("form.reminderMinutesLabel")}
            className="w-24"
            value={custom}
            onChange={(event) => setReminder(Math.min(10080, Math.max(1, Number(event.target.value) || 1)))}
          />
        ) : null}
      </div>
    </div>
  );
}
