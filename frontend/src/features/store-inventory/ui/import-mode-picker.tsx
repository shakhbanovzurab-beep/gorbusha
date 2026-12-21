"use client";

import { cn } from "cn";

import type { ImportMode } from "../model/price-import";

const OPTIONS: { value: ImportMode; title: string; hint: string }[] = [
  {
    value: "merge",
    title: "Добавить и обновить",
    hint: "Товары из файла добавятся к текущим, совпадения по артикулу обновятся.",
  },
  {
    value: "replace",
    title: "Заменить прайс-лист",
    hint: "Товары, которых нет в новом файле, удалятся. Категории сохранятся, цены в открытых заказах обновятся.",
  },
];

/** Выбор режима импорта: обычное обновление или полная замена ручных товаров. */
export function ImportModePicker({
  mode,
  onChange,
  disabled,
}: {
  mode: ImportMode;
  onChange: (mode: ImportMode) => void;
  disabled: boolean;
}) {
  return (
    <fieldset className="grid gap-2" disabled={disabled}>
      <legend className="sr-only">Режим импорта</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {OPTIONS.map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex cursor-pointer items-start gap-2 rounded-lg border px-3 py-2.5 transition-colors",
              mode === option.value ? "border-primary bg-primary/5" : "border-border bg-background hover:bg-muted/40",
              disabled && "cursor-not-allowed opacity-60",
            )}
          >
            <input
              type="radio"
              name="store-import-mode"
              value={option.value}
              checked={mode === option.value}
              onChange={() => onChange(option.value)}
              className="mt-0.5 size-4 shrink-0 accent-primary"
            />
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="font-medium text-sm">{option.title}</span>
              <span className="text-muted-foreground text-xs">{option.hint}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
