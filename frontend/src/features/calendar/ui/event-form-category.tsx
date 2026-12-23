"use client";

import { useState } from "react";

import { Plus } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

import type { CalendarCategory, EventDraft } from "../domain/calendar-event";
import { DEFAULT_EVENT_COLOR } from "../domain/event-colors";

/** Категория события; новую можно завести прямо здесь. */
export function EventFormCategory({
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
  const [newCategory, setNewCategory] = useState(false);
  const [categoryName, setCategoryName] = useState("");
  const [categoryColor, setCategoryColor] = useState(DEFAULT_EVENT_COLOR);
  const [savingCategory, setSavingCategory] = useState(false);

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
            <NativeSelectOption key={category.id} value={category.id}>
              {category.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <Button
          type="button"
          size="icon"
          variant="outline"
          aria-label={t("form.newCategory")}
          onClick={() => setNewCategory((open) => !open)}
        >
          <Plus />
        </Button>
      </div>
      {newCategory ? (
        <div className="flex gap-1.5">
          <Input
            value={categoryName}
            onChange={(event) => setCategoryName(event.target.value)}
            placeholder={t("form.categoryName")}
          />
          <Input
            type="color"
            className="w-12 p-1"
            aria-label={t("form.color")}
            value={categoryColor}
            onChange={(event) => setCategoryColor(event.target.value)}
          />
          <Button type="button" size="sm" disabled={savingCategory} onClick={createCategory}>
            {common("actions.create")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
