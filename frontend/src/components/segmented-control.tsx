import type { ReactNode } from "react";

import type { LucideIcon } from "lucide-react";

import { segmentedItemClass } from "./segmented-item";

export interface SegmentedOption<T extends string> {
  key: T;
  label: string;
  icon?: LucideIcon;
  /** Число рядом с подписью, например сколько заказов в этой стадии. */
  count?: number;
}

/** Дорожка переключателя: на узком экране — одна строка, которая листается вбок, а не переносится. */
const TRACK =
  "no-scrollbar flex w-full min-w-0 max-w-full gap-0.5 overflow-x-auto overscroll-x-contain rounded-lg border border-border bg-muted/50 p-0.5 sm:w-auto dark:border-input";

/** Дорожка для своих кнопок или ссылок. */
export function SegmentedTrack({ label, children }: { label: string; children: ReactNode }) {
  return (
    // biome-ignore lint/a11y/useSemanticElements: fieldset не умеет прокручиваться вбок и сжиматься внутри flex.
    <div role="group" data-slot="segmented-track" aria-label={label} className={TRACK}>
      {children}
    </div>
  );
}

/** Выбор одного из нескольких видов, периодов или стадий: одинаковый на всех экранах. */
export function SegmentedControl<T extends string>({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: readonly SegmentedOption<T>[];
}) {
  return (
    <SegmentedTrack label={label}>
      {options.map(({ key, label: text, icon: Icon, count }) => (
        <button
          key={key}
          type="button"
          data-slot="segmented-item"
          aria-pressed={value === key}
          onClick={(event) => {
            // Наполовину видимая кнопка у края дорожки доезжает целиком.
            event.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
            onChange(key);
          }}
          className={segmentedItemClass(value === key)}
        >
          {Icon ? <Icon className="size-4" aria-hidden="true" /> : null}
          {text}
          {count === undefined ? null : <span className="text-xs tabular-nums opacity-60">{count}</span>}
        </button>
      ))}
    </SegmentedTrack>
  );
}
