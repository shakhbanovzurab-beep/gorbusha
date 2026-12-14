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
        if (event.key === "Enter" && !event.nativeEvent.isComposing) event.currentTarget.blur();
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

/** A number cell: commits a parsed value on blur or Enter; an empty cell is `null` when allowed. */
export function EditableNumber({
  value,
  label,
  nullable = false,
  whole = false,
  onCommit,
}: {
  value: number | null;
  label: string;
  nullable?: boolean;
  whole?: boolean;
  onCommit: (value: number | null) => void;
}) {
  const shown = value === null ? "" : String(value);
  const [draft, setDraft] = useState(shown);

  const commit = () => {
    const text = draft.replace(/\s/g, "").replace(",", ".");
    if (text === "") {
      if (nullable && value !== null) onCommit(null);
      else setDraft(shown);
      return;
    }
    const parsed = Number(text);
    const valid = Number.isFinite(parsed) && parsed >= 0 && (!whole || Number.isInteger(parsed));
    if (!valid) {
      setDraft(shown);
      return;
    }
    if (parsed !== value) onCommit(parsed);
  };

  return (
    <input
      value={draft}
      inputMode={whole ? "numeric" : "decimal"}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter" && !event.nativeEvent.isComposing) event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(shown);
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      placeholder="—"
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}
