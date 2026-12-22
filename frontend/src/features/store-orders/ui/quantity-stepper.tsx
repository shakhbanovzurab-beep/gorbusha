"use client";

import { useState } from "react";

import { cn } from "cn";
import { Minus, Plus } from "lucide-react";

interface QuantityStepperProps {
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  ariaLabel: string;
  className?: string;
  compact?: boolean;
}

/**
 * A compact quantity control for catalogue rows and order lines. Plus and minus apply at once; a typed value
 * commits on blur or Enter, so a two-digit quantity never collapses to one while the person types.
 */
export function QuantityStepper({
  value,
  onChange,
  min = 1,
  max = 9999,
  ariaLabel,
  className,
  compact = false,
}: QuantityStepperProps) {
  // Пока поле в фокусе, показываем введённый текст; иначе — значение из родителя, чтобы доходили и массовые правки.
  const [draft, setDraft] = useState<string | null>(null);
  const text = draft ?? String(value);

  const clamp = (next: number) => Math.max(min, Math.min(max, Math.round(next)));
  const commit = (next: number) => {
    const clamped = clamp(next);
    setDraft(null);
    onChange(clamped);
  };
  const commitText = () => {
    const parsed = Number(text.replace(",", "."));
    commit(Number.isFinite(parsed) ? parsed : value);
  };

  return (
    <div
      className={cn(
        "inline-flex h-8 items-center pointer-coarse:h-10 rounded-md border bg-background",
        compact ? "gap-0" : "gap-0.5",
        className,
      )}
    >
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          commit(value - 1);
        }}
        disabled={value <= min}
        aria-label={`Уменьшить количество: ${ariaLabel}`}
        className="flex size-7 pointer-coarse:h-full pointer-coarse:w-10 items-center justify-center rounded-s-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40"
      >
        <Minus className="size-3.5" />
      </button>
      <input
        type="text"
        inputMode="numeric"
        value={text}
        aria-label={ariaLabel}
        onClick={(event) => event.stopPropagation()}
        onFocus={() => setDraft(String(value))}
        onBlur={() => commitText()}
        onChange={(event) => {
          const next = event.target.value;
          if (!/^\d*$/.test(next)) return;
          setDraft(next);
          const parsed = Number(next);
          if (next !== "" && Number.isFinite(parsed) && parsed >= min) onChange(clamp(parsed));
        }}
        onKeyDown={(event) => {
          event.stopPropagation();
          if (event.key === "Enter") {
            event.preventDefault();
            commitText();
            event.currentTarget.blur();
          }
        }}
        className="h-full w-10 border-x pointer-coarse:w-13 bg-transparent text-center font-medium text-sm tabular-nums outline-none focus:bg-muted/40"
      />
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          commit(value + 1);
        }}
        disabled={value >= max}
        aria-label={`Увеличить количество: ${ariaLabel}`}
        className="flex size-7 pointer-coarse:h-full pointer-coarse:w-10 items-center justify-center rounded-e-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40"
      >
        <Plus className="size-3.5" />
      </button>
    </div>
  );
}
