"use client";

import type { ProductImportSummary } from "../model/price-import";

export interface ImportResult {
  key: string;
  name: string;
  summary?: ProductImportSummary;
  error?: string;
}

function summaryLine(summary: ProductImportSummary): string {
  return [
    `Добавлено ${summary.created}`,
    `обновлено ${summary.updated}`,
    summary.removed > 0 ? `удалено ${summary.removed}` : null,
    `пропущено ${summary.skipped}`,
  ]
    .filter((part) => part !== null)
    .join(" · ");
}

/** Итог по каждому загруженному файлу: счётчики изменений или причина ошибки. */
export function ImportResults({ results }: { results: ImportResult[] }) {
  if (results.length === 0) return null;
  return (
    <ul className="flex flex-col gap-2">
      {results.map((item) => (
        <li key={item.key} className="rounded-lg border bg-muted/20 px-3 py-2 text-sm">
          <p className="font-medium">{item.name}</p>
          {item.summary ? (
            <p className="text-muted-foreground">{summaryLine(item.summary)}</p>
          ) : (
            <p className="text-destructive">{item.error}</p>
          )}
        </li>
      ))}
    </ul>
  );
}
