"use client";

import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { StoreProduct } from "@/features/store-inventory/domain/product";
import { integer } from "@/features/store-portal/domain/format";

/** One line being edited in the manual sale form. */
export interface ManualSaleLineDraft {
  id: string;
  sku: string;
  name: string;
  quantity: number;
  price: number;
  cost: number;
}

export const emptyManualSaleLine = (): ManualSaleLineDraft => ({
  id: crypto.randomUUID(),
  sku: "",
  name: "",
  quantity: 1,
  price: 0,
  cost: 0,
});

/** The editable fields of one sale line: a catalogue pick prefills them, the rest stays manual. */
export function ManualSaleLineEditor({
  products,
  line,
  onChange,
  onPick,
  onAdd,
}: {
  products: StoreProduct[];
  line: ManualSaleLineDraft;
  onChange: (line: ManualSaleLineDraft) => void;
  onPick: (key: string) => void;
  onAdd: () => void;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border bg-muted/20 p-3">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="manual-sale-product">Товар из «Моих товаров»</Label>
        <Select value="" onValueChange={onPick}>
          <SelectTrigger id="manual-sale-product">
            <SelectValue placeholder="Выберите товар или заполните вручную" />
          </SelectTrigger>
          <SelectContent>
            {products.map((product) => (
              <SelectItem
                key={product.productId ?? product.id ?? product.sku}
                value={product.productId ?? product.id ?? product.sku}
              >
                {product.name} · {integer(product.stock)} шт.
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="manual-sale-name">Название</Label>
          <Input
            id="manual-sale-name"
            value={line.name}
            onChange={(event) => onChange({ ...line, name: event.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="manual-sale-sku">SKU</Label>
          <Input
            id="manual-sale-sku"
            value={line.sku}
            onChange={(event) => onChange({ ...line, sku: event.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="manual-sale-qty">Количество</Label>
          <Input
            id="manual-sale-qty"
            type="number"
            min={1}
            value={line.quantity}
            onChange={(event) => onChange({ ...line, quantity: Math.max(1, Number(event.target.value) || 1) })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="manual-sale-price">Цена продажи</Label>
          <Input
            id="manual-sale-price"
            type="number"
            min={0}
            value={line.price}
            onChange={(event) => onChange({ ...line, price: Math.max(0, Number(event.target.value) || 0) })}
          />
        </div>
      </div>
      <div className="flex items-end justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="manual-sale-cost">Закупка</Label>
          <Input
            id="manual-sale-cost"
            type="number"
            min={0}
            value={line.cost}
            onChange={(event) => onChange({ ...line, cost: Math.max(0, Number(event.target.value) || 0) })}
            className="w-32"
          />
        </div>
        <Button type="button" variant="outline" onClick={onAdd}>
          <Plus />
          Добавить позицию
        </Button>
      </div>
    </div>
  );
}
