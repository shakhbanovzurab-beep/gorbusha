import { ShoppingCart, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { integer } from "@/features/store-portal/domain/format";

/** The bar above the market when rows are selected: a common quantity and one bulk add. */
export function ProductsBulkBar({
  count,
  quantity,
  onQuantityChange,
  onAdd,
  onClear,
}: {
  count: number;
  quantity: number;
  onQuantityChange: (quantity: number) => void;
  onAdd: () => void;
  onClear: () => void;
}) {
  if (count === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 px-3 py-2">
      <span className="font-medium text-sm">Выбрано {integer(count)}</span>
      <span className="text-muted-foreground text-sm">Количество каждой позиции:</span>
      <Input
        type="number"
        inputMode="numeric"
        min={1}
        max={9999}
        value={quantity}
        onChange={(event) => {
          const next = Number(event.target.value);
          onQuantityChange(Number.isFinite(next) && next > 0 ? Math.min(9999, Math.round(next)) : 1);
        }}
        aria-label="Количество для выбранных товаров"
        className="h-8 w-20"
      />
      <Button type="button" size="sm" onClick={onAdd}>
        <ShoppingCart />
        Добавить выбранные
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={onClear}>
        <X />
        Снять выбор
      </Button>
    </div>
  );
}
