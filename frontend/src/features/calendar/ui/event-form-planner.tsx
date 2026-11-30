"use client";

import { useState } from "react";

import { Plus } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { toast } from "sonner";

import type { CalendarCategory, EventDraft, EventPriority } from "../domain/calendar-event";
import { EventFormRepeat } from "./event-form-repeat";

const COLORS = ["#2563EB", "#7C3AED", "#DC2626", "#16A34A", "#EA580C", "#CA8A04", "#0891B2", "#DB2777"];
const PRIORITIES: EventPriority[] = ["none", "low", "medium", "high"];
const PRESETS = [5, 15, 30, 60, 1440] as const;
const REMINDER_LABEL = {
  5: "form.reminderFive",
  15: "form.reminderFifteen",
  30: "form.reminderThirty",
  60: "form.reminderHour",
  1440: "form.reminderDay",
} as const;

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
  const common = useTranslations("common");
  const priorities = useTranslations("kanban");
  const [newCategory, setNewCategory] = useState(false);
  const [categoryName, setCategoryName] = useState("");
  const [categoryColor, setCategoryColor] = useState(COLORS[0]!);
  const [savingCategory, setSavingCategory] = useState(false);
  const first = draft.reminders[0];
  const [custom, setCustom] = useState(first && !PRESETS.includes(first as 5) ? first : 15);
  const [customMode, setCustomMode] = useState(
    first !== undefined && !PRESETS.includes(first as 5),
  );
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
  const createCategory = () => {
    const name = categoryName.trim();
    if (!name || savingCategory) return;
    setSavingCategory(true);
    void onCreateCategory(name, categoryColor).then(
      (row) => {
        patch({ categoryId: row.id });
        setNewCategory(false);
        setCategoryName("");
        setSavingCategory(false);
      },
      () => {
        setSavingCategory(false);
        toast.error(t("saveFailed"));
      },
    );
  };

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label>{t("form.color")}</Label>
          <div className="flex flex-wrap items-center gap-1.5">
            {COLORS.map((color) => (
              <button
                key={color}
                type="button"
                aria-label={t("form.color")}
                onClick={() => patch({ color })}
                className="size-6 rounded-full border-2"
                style={{ backgroundColor: color, borderColor: draft.color === color ? "var(--foreground)" : "transparent" }}
              />
            ))}
            <Input
              type="color"
              className="h-8 w-12 p-1"
              value={draft.color ?? COLORS[0]}
              onChange={(event) => patch({ color: event.target.value })}
            />
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-category">{t("form.category")}</Label>
          <div className="flex gap-1.5">
            <NativeSelect
              id="event-category"
              className="w-full"
              value={draft.categoryId ?? ""}
              onChange={(event) => patch({ categoryId: event.target.value || null })}
            >
              <NativeSelectOption value="">{t("form.noCategory")}</NativeSelectOption>
              {categories.map((category) => (
                <NativeSelectOption key={category.id} value={category.id}>{category.name}</NativeSelectOption>
              ))}
            </NativeSelect>
            <Button type="button" size="icon" variant="outline" aria-label={t("form.newCategory")} onClick={() => setNewCategory((open) => !open)}>
              <Plus />
            </Button>
          </div>
          {newCategory ? (
            <div className="flex gap-1.5">
              <Input value={categoryName} onChange={(event) => setCategoryName(event.target.value)} placeholder={t("form.categoryName")} />
              <Input type="color" className="w-12 p-1" aria-label={t("form.color")} value={categoryColor} onChange={(event) => setCategoryColor(event.target.value)} />
              <Button type="button" size="sm" disabled={savingCategory} onClick={createCategory}>{common("actions.create")}</Button>
            </div>
          ) : null}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-priority">{t("form.priority")}</Label>
          <NativeSelect id="event-priority" className="w-full" value={draft.priority} onChange={(event) => patch({ priority: event.target.value as EventPriority })}>
            {PRIORITIES.map((value) => (
              <NativeSelectOption key={value} value={value}>{priorities(`priority.${value}`)}</NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-reminder">{t("form.reminder")}</Label>
          <div className="flex gap-1.5">
            <NativeSelect id="event-reminder" className="w-full" value={mode} onChange={(event) => setMode(event.target.value)}>
              <NativeSelectOption value="none">{t("form.noReminder")}</NativeSelectOption>
              {PRESETS.map((minutes) => (
                <NativeSelectOption key={minutes} value={String(minutes)}>{t(REMINDER_LABEL[minutes])}</NativeSelectOption>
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
      </div>

      <EventFormRepeat draft={draft} patch={patch} />
    </>
  );
}
