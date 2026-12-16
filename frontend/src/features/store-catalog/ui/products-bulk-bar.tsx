"use client";

import { ShoppingCart } from "lucide-react";

import { BulkSelectionBar } from "@/components/bulk-selection-bar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** The floating bar above the market when rows are selected: a common quantity and one bulk add. */
export function ProductsBulkBar({
  count,
  quantity,
  pending = false,
  onQuantityChange,
  onAdd,
  onClear,
}: {
  count: number;
  quantity: number;
  pending?: boolean;
  onQuantityChange: (quantity: number) => void;
  onAdd: () => void;
  onClear: () => void;
}) {
  if (count === 0) return null;
  return (
    <BulkSelectionBar count={count} pending={pending} onClear={onClear} className="w-[min(44rem,calc(100vw-2rem))]">
      <span className="whitespace-nowrap text-muted-foreground text-sm">Количество каждой позиции:</span>
      <Input
        type="number"
        inputMode="numeric"
        min={1}
        max={9999}
        value={quantity}
        disabled={pending}
        onChange={(event) => {
          const next = Number(event.target.value);
          onQuantityChange(Number.isFinite(next) && next > 0 ? Math.min(9999, Math.round(next)) : 1);
        }}
        aria-label="Количество для выбранных товаров"
        className="h-8 w-20"
      />
      <Button type="button" variant="outline" size="sm" onClick={onAdd} disabled={pending}>
        <ShoppingCart data-icon="inline-start" />
        Добавить выбранные
      </Button>
    </BulkSelectionBar>
  );
}
