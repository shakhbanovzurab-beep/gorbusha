"use client";

import { cn } from "cn";

import type { DiffRow } from "../domain/config-diff";

function DiffCell({
  text,
  tone,
  side,
}: {
  text: string | null;
  tone: "same" | "removed" | "added";
  side: "left" | "right";
}) {
  return (
    <div
      data-code=""
      data-diff={tone === "same" || text === null ? undefined : tone}
      className={cn(
        "min-h-5 whitespace-pre-wrap break-words px-2 py-0.5 font-mono text-xs leading-5",
        tone === "removed" && text !== null && "bg-destructive/10 text-destructive",
        tone === "added" && text !== null && "bg-emerald-500/10 text-emerald-800 dark:text-emerald-300",
        text === null && "bg-muted/40",
      )}
    >
      <span className="mb-0.5 block font-sans text-[10px] text-muted-foreground sm:hidden">
        {side === "left" ? "Было" : "Стало"}
      </span>
      {text === null ? null : (
        <>
          {tone === "same" ? null : <span className="sr-only">{tone === "removed" ? "Удалено: " : "Добавлено: "}</span>}
          {text === "" ? " " : text}
        </>
      )}
    </div>
  );
}

/** Построчное сравнение бок о бок: слева удалённое, справа добавленное. */
export function DiffTable({ rows, changesOnly }: { rows: DiffRow[]; changesOnly: boolean }) {
  const visible = rows
    .map((row, index) => ({ row, line: index + 1 }))
    .filter(({ row }) => !changesOnly || row.kind === "changed");

  if (visible.length === 0) {
    return <p className="p-6 text-center text-muted-foreground text-sm">Различий нет — конфигурации совпадают.</p>;
  }

  return (
    <div className="flex flex-col divide-y sm:grid sm:grid-cols-2 sm:divide-x sm:divide-y-0">
      {visible.map(({ row, line }) => (
        <div key={line} className="contents">
          <DiffCell text={row.left} side="left" tone={row.kind === "same" ? "same" : "removed"} />
          <DiffCell text={row.right} side="right" tone={row.kind === "same" ? "same" : "added"} />
        </div>
      ))}
    </div>
  );
}
