"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import type { CalendarCategory, EventDraft } from "../domain/calendar-event";
import { EventFormPlanner } from "./event-form-planner";
import { EventFormSchedule } from "./event-form-schedule";

/** The full event form: quick enough for a title, complete when the person needs it. */
export function EventForm({
  draft: initial,
  categories,
  onCreateCategory,
  onSave,
  onCancel,
}: {
  draft: EventDraft;
  categories: CalendarCategory[];
  onCreateCategory: (name: string, color: string) => Promise<CalendarCategory>;
  onSave: (draft: EventDraft) => Promise<void> | void;
  onCancel: () => void;
}) {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
  const [draft, setDraft] = useState(initial);
  const [saving, setSaving] = useState(false);
  const patch = (change: Partial<EventDraft>) => setDraft((current) => ({ ...current, ...change }));
  const save = () => {
    if (!draft.title.trim() || saving) return;
    setSaving(true);
    void Promise.resolve(
      onSave({ ...draft, reminders: [...new Set(draft.reminders)].sort((a, b) => a - b) }),
    ).finally(() => setSaving(false));
  };

  return (
    <div className="flex max-h-[85dvh] flex-col gap-4 overflow-y-auto">
      <DialogHeader>
        <DialogTitle>{t(initial.title ? "form.editTitle" : "form.newTitle")}</DialogTitle>
      </DialogHeader>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="event-title">{common("fields.name")}</Label>
        <Input
          id="event-title"
          autoFocus
          value={draft.title}
          onChange={(event) => patch({ title: event.target.value })}
          placeholder={t("form.namePlaceholder")}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="event-description">{t("form.description")}</Label>
        <Textarea
          id="event-description"
          rows={3}
          value={draft.description}
          onChange={(event) => patch({ description: event.target.value })}
          placeholder={t("form.descriptionPlaceholder")}
        />
      </div>
      <EventFormSchedule draft={draft} patch={patch} />
      <EventFormPlanner
        draft={draft}
        patch={patch}
        categories={categories}
        onCreateCategory={onCreateCategory}
      />
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>{common("actions.cancel")}</Button>
        <Button type="button" onClick={save} disabled={!draft.title.trim() || saving}>
          {common("actions.save")}
        </Button>
      </DialogFooter>
    </div>
  );
}
