import { useState } from "react";

import { Minus, Plus, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { integer } from "@/features/store-portal/domain/format";

/** Bulk operations on selected order lines: quantity by steps or exact value, and removal. */
export function DraftBulkBar({
  count,
  onAdjust,
  onSet,
  onRemove,
  onClear,
}: {
  count: number;
  onAdjust: (delta: number) => void;
  onSet: (quantity: number) => void;
  onRemove: () => void;
  onClear: () => void;
}) {
  const [quantity, setQuantity] = useState(1);
  if (count === 0) return null;
  const next = Math.max(1, Math.min(9999, Number.isFinite(quantity) ? Math.round(quantity) : 1));

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/40 px-2.5 py-2">
      <span className="font-medium text-sm">Выбрано {integer(count)}</span>
      <div className="flex items-center gap-1">
        <Button type="button" variant="outline" size="icon-sm" onClick={() => onAdjust(-1)} aria-label="Уменьшить на 1">
          <Minus />
        </Button>
        <Button type="button" variant="outline" size="icon-sm" onClick={() => onAdjust(1)} aria-label="Увеличить на 1">
          <Plus />
        </Button>
      </div>
      <div className="flex items-center gap-1">
        <Input
          type="number"
          inputMode="numeric"
          min={1}
          max={9999}
          value={quantity}
          onChange={(event) => setQuantity(Number(event.target.value) || 1)}
          aria-label="Новое количество для выбранных позиций"
          className="h-8 w-20"
        />
        <Button type="button" variant="outline" size="sm" onClick={() => onSet(next)}>
          Применить
        </Button>
      </div>
      <Button type="button" variant="outline" size="sm" className="text-destructive" onClick={onRemove}>
        <Trash2 />
        Удалить
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={onClear}>
        <X />
        Снять
      </Button>
    </div>
  );
}
