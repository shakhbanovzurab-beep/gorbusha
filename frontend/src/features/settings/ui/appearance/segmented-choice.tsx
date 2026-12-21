"use client";

import type { ReactNode } from "react";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

/**
 * Выбор одного из нескольких значений — сегменты, как у остальных настроек. Повторное нажатие на выбранный
 * сегмент ничего не снимает: у настройки всегда есть значение.
 */
export function SegmentedChoice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly { value: T; label: ReactNode; title?: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      value={value}
      aria-label={label}
      className="max-w-full flex-wrap"
      onValueChange={(next) => {
        const option = options.find((item) => item.value === next);
        if (option && option.value !== value) onChange(option.value);
      }}
    >
      {options.map((option) => (
        <ToggleGroupItem key={option.value} value={option.value} title={option.title} className="px-2.5 sm:px-3">
          {option.label}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
