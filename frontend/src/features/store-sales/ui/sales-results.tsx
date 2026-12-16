"use client";

import { Receipt } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { StoreSale } from "../domain/sale";
import { SalesTable } from "./sales-table";

export type SalesResultsStatus = "pending" | "error" | "empty" | "ready";

/** The sales list area: loading, failure, empty state or the selectable table. */
export function SalesResults({
  status,
  sales,
  selected,
  onOpen,
  onDelete,
  onToggle,
  onToggleAll,
  onRetry,
}: {
  status: SalesResultsStatus;
  sales: StoreSale[];
  selected: Set<string>;
  onOpen: (sale: StoreSale) => void;
  onDelete: (sale: StoreSale) => void;
  onToggle: (sale: StoreSale, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
  onRetry: () => void;
}) {
  if (status === "pending") {
    return (
      <div className="rounded-xl border bg-card px-6 py-16 text-center text-muted-foreground text-sm">
        Загружаем продажи…
      </div>
    );
  }
  if (status === "error") {
    return (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <p className="font-medium">Не удалось загрузить продажи</p>
        <Button type="button" variant="outline" onClick={onRetry}>
          Повторить
        </Button>
      </div>
    );
  }
  if (status === "empty") {
    return (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <Receipt className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">Продаж не найдено</p>
          <p className="text-muted-foreground text-sm">Измените период или поисковый запрос.</p>
        </div>
      </div>
    );
  }
  return (
    <SalesTable
      sales={sales}
      selected={selected}
      onOpen={onOpen}
      onDelete={onDelete}
      onToggle={onToggle}
      onToggleAll={onToggleAll}
    />
  );
}
