"use client";

import type { ReactNode } from "react";

import { Package } from "lucide-react";

import { Button } from "@/components/ui/button";

export type ResultsStatus = "pending" | "error" | "empty" | "ready";

/** What the list area shows: loading, an error with retry, an empty state, or the table. */
export function resultsStatus(query: { isPending: boolean; isError: boolean }, count: number): ResultsStatus {
  if (query.isPending) return "pending";
  if (query.isError) return "error";
  return count === 0 ? "empty" : "ready";
}

/** The list area of «Мои товары»; the table comes in as children once there are rows. */
export function ProductsResults({
  status,
  onRetry,
  onAdd,
  children,
}: {
  status: ResultsStatus;
  onRetry: () => void;
  onAdd: () => void;
  children: ReactNode;
}) {
  if (status === "pending") {
    return (
      <div className="rounded-xl border bg-card px-6 py-16 text-center text-muted-foreground text-sm">
        Загружаем товары…
      </div>
    );
  }
  if (status === "error") {
    return (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <p className="font-medium">Не удалось загрузить товары</p>
        <Button type="button" variant="outline" onClick={onRetry}>
          Повторить
        </Button>
      </div>
    );
  }
  if (status === "empty") {
    return (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <Package className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">Товаров не найдено</p>
          <p className="text-muted-foreground text-sm">Закупите товары у поставщиков или добавьте позицию вручную.</p>
        </div>
        <Button type="button" variant="outline" onClick={onAdd}>
          Добавить товар
        </Button>
      </div>
    );
  }
  return children;
}
