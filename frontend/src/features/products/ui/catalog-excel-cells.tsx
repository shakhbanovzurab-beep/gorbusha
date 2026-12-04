import { useState } from "react";

import { cn } from "cn";
import { Loader2, TriangleAlert } from "lucide-react";

import { CELL } from "./catalog-excel-styles";

/** The row's number, or what is happening with its last edit. */
export function SaveMark({ index, saving, broken }: { index: number; saving: boolean; broken: boolean }) {
  if (saving) return <Loader2 className="ms-auto size-3.5 animate-spin" aria-label="Сохраняется" />;
  if (broken) return <TriangleAlert className="ms-auto size-3.5 text-destructive" aria-label="Не сохранено" />;
  return <>{index}</>;
}

/** A text cell: saving on blur or Enter, and not on every keystroke. */
export function EditableText({
  value,
  label,
  maxLength,
  bold = false,
  onCommit,
}: {
  value: string;
  label: string;
  maxLength: number;
  bold?: boolean;
  onCommit: (value: string) => void;
}) {
  const [draft, setDraft] = useState(value);

  const commit = () => {
    if (draft.trim() === value.trim()) return;
    onCommit(draft.trim());
  };

  return (
    <input
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter" && !event.nativeEvent.isComposing) event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(value);
          event.currentTarget.blur();
        }
      }}
      maxLength={maxLength}
      aria-label={label}
      className={cn(CELL, bold && "font-medium")}
    />
  );
}

/** A price cell: roubles with kopecks, committed on blur or Enter. */
export function MoneyCell({
  value,
  label,
  onCommit,
}: {
  value: number;
  label: string;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState(String(round2(value)));

  const commit = () => {
    const parsed = Number(draft.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) {
      setDraft(String(round2(value)));
      return;
    }
    if (round2(parsed) === round2(value)) return;
    onCommit(round2(parsed));
  };

  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      step="0.01"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(String(round2(value)));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

/** A two-letter ISO country cell: JP, AE, AU; an empty value means «no country». */
export function CountryCodeCell({
  value,
  label,
  onCommit,
}: {
  value: string | null;
  label: string;
  onCommit: (value: string | null) => void;
}) {
  const [draft, setDraft] = useState(value ?? "");

  const commit = () => {
    const code = draft.trim().toUpperCase();
    if (code === "") {
      if (value === null) setDraft("");
      else onCommit(null);
      return;
    }
    if (!/^[A-Z]{2}$/.test(code)) {
      setDraft(value ?? "");
      return;
    }
    if (code === (value ?? "")) return;
    onCommit(code);
  };

  return (
    <input
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(value ?? "");
          event.currentTarget.blur();
        }
      }}
      maxLength={2}
      aria-label={label}
      placeholder="—"
      className={cn(CELL, "w-16 text-center font-mono uppercase")}
    />
  );
}

/** A percentage cell: a number, committed on blur or Enter. */
export function MarkupCell({
  value,
  label,
  onCommit,
}: {
  value: number;
  label: string;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState(String(round2(value)));

  const commit = () => {
    const parsed = Number(draft.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) {
      setDraft(String(round2(value)));
      return;
    }
    if (round2(parsed) === round2(value)) return;
    onCommit(parsed);
  };

  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      step="0.1"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(String(round2(value)));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

/** A stock cell: a whole quantity, an empty value leaves the stock unknown. */
export function StockCell({
  value,
  label,
  onCommit,
}: {
  value: number | null;
  label: string;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState(value === null ? "" : String(value));

  const commit = () => {
    if (draft.trim() === "") {
      if (value !== null) setDraft(String(value));
      return;
    }
    const parsed = Number(draft);
    if (!Number.isInteger(parsed) || parsed < 0) {
      setDraft(value === null ? "" : String(value));
      return;
    }
    if (parsed === value) return;
    onCommit(parsed);
  };

  return (
    <input
      type="number"
      inputMode="numeric"
      min={0}
      step="1"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(value === null ? "" : String(value));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

const round2 = (value: number) => Math.round(value * 100) / 100;
