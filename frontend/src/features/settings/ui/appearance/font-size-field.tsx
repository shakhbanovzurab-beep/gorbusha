"use client";

import { useState } from "react";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useTranslations } from "use-intl";

import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { clampSize } from "@/features/preferences/domain/appearance";

type Bounds = { min: number; max: number; step: number };

/**
 * Размер шрифта в пикселях: поле со стрелками, как в системных настройках. Значение в границах применяется
 * сразу, пока человек печатает; выход за границы поправляется, когда поле теряет фокус. Сохраняет владелец
 * значения, с паузой, — поэтому стрелки не шлют запрос на каждый шаг. Цифры поля не размываются в режиме
 * стримера: это размер шрифта, а не данные.
 */
export function FontSizeField({
  id,
  value,
  bounds,
  onChange,
}: {
  id: string;
  value: number;
  bounds: Bounds;
  onChange: (value: number) => void;
}) {
  const t = useTranslations("settingsAppearance");
  const [draft, setDraft] = useState<string | null>(null);
  const change = (next: number) => {
    if (next !== value) onChange(next);
  };
  const commit = (raw: string) => {
    setDraft(null);
    if (raw.trim() !== "") change(clampSize(Number(raw), bounds));
  };

  return (
    <div data-sensitive="false" className="flex items-center gap-2">
      <InputGroup className="w-20">
        <InputGroupInput
          id={id}
          type="number"
          inputMode="numeric"
          min={bounds.min}
          max={bounds.max}
          step={bounds.step}
          value={draft ?? String(value)}
          className="tabular-nums [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
          onChange={(event) => {
            const raw = event.target.value;
            setDraft(raw);
            const next = Number(raw);
            if (raw !== "" && Number.isInteger(next) && next >= bounds.min && next <= bounds.max) change(next);
          }}
          onBlur={(event) => commit(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") commit(event.currentTarget.value);
          }}
        />
        <InputGroupAddon align="inline-end" className="flex-col gap-0 py-0 pe-1">
          <InputGroupButton
            size="icon-xs"
            className="h-3.5"
            aria-label={t("larger")}
            aria-controls={id}
            disabled={value >= bounds.max}
            onClick={() => change(clampSize(value + bounds.step, bounds))}
          >
            <ChevronUp aria-hidden="true" />
          </InputGroupButton>
          <InputGroupButton
            size="icon-xs"
            className="h-3.5"
            aria-label={t("smaller")}
            aria-controls={id}
            disabled={value <= bounds.min}
            onClick={() => change(clampSize(value - bounds.step, bounds))}
          >
            <ChevronDown aria-hidden="true" />
          </InputGroupButton>
        </InputGroupAddon>
      </InputGroup>
      <span className="text-muted-foreground text-sm">{t("unit")}</span>
    </div>
  );
}
