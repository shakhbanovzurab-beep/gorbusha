"use client";

import type { ReactNode } from "react";

import { cn } from "cn";

export type DashboardColumn<T> = {
  key: string;
  label: string;
  value: (row: T) => string | number | null;
  render?: (row: T) => ReactNode;
  align?: "right";
};

/** Карточки строк таблицы дашборда: на телефоне и планшете широкие колонки не помещаются. */
export function DashboardTableCards<T>({
  rows,
  columns,
  rowKey,
  empty,
}: {
  rows: T[];
  columns: DashboardColumn<T>[];
  rowKey: (row: T) => string;
  empty: string;
}) {
  if (rows.length === 0) {
    return <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground text-sm">{empty}</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {rows.map((row) => (
        <li key={rowKey(row)} className="min-w-0 rounded-xl border bg-card p-3">
          <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
            {columns.map((column, index) => (
              <div
                key={column.key}
                className={cn("flex min-w-0 flex-col gap-0.5", index === 0 && "col-span-2 border-b pb-2")}
              >
                <dt className="text-muted-foreground text-xs">{column.label}</dt>
                <dd className={cn("min-w-0 break-words", column.align === "right" && "tabular-nums")}>
                  {column.render ? column.render(row) : column.value(row)}
                </dd>
              </div>
            ))}
          </dl>
        </li>
      ))}
    </ul>
  );
}
