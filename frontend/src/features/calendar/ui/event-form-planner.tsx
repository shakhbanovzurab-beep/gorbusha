"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

import type { CalendarCategory, EventDraft, EventPriority } from "../domain/calendar-event";
import { DEFAULT_EVENT_COLOR, EVENT_COLORS } from "../domain/event-colors";
import { EventFormCategory } from "./event-form-category";
import { EventFormReminder } from "./event-form-reminder";
import { EventFormRepeat } from "./event-form-repeat";

const PRIORITIES: EventPriority[] = ["none", "low", "medium", "high"];

/** The planner's own fields: colour, category, priority, reminder, repeat and link. */
export function EventFormPlanner({
  draft,
  patch,
  categories,
  onCreateCategory,
}: {
  draft: EventDraft;
  patch: (change: Partial<EventDraft>) => void;
  categories: CalendarCategory[];
  onCreateCategory: (name: string, color: string) => Promise<CalendarCategory>;
}) {
  const t = useTranslations("calendar");
  const priorities = useTranslations("kanban");
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label>{t("form.color")}</Label>
          <div className="flex flex-wrap items-center gap-1.5">
            {EVENT_COLORS.map((color) => (
              <button
                key={color}
                type="button"
                aria-label={t("form.color")}
                onClick={() => patch({ color })}
                className="size-6 rounded-full border-2"
                style={{
                  backgroundColor: color,
                  borderColor: draft.color === color ? "var(--foreground)" : "transparent",
                }}
              />
            ))}
            <Input
              type="color"
              className="h-8 w-12 p-1"
              value={draft.color ?? DEFAULT_EVENT_COLOR}
              onChange={(event) => patch({ color: event.target.value })}
            />
          </div>
        </div>
        <EventFormCategory draft={draft} patch={patch} categories={categories} onCreateCategory={onCreateCategory} />
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-priority">{t("form.priority")}</Label>
          <NativeSelect
            id="event-priority"
            className="w-full"
            value={draft.priority}
            onChange={(event) => patch({ priority: event.target.value as EventPriority })}
          >
            {PRIORITIES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {priorities(`priority.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <EventFormReminder draft={draft} patch={patch} />
      </div>

      <EventFormRepeat draft={draft} patch={patch} />
    </>
  );
}
