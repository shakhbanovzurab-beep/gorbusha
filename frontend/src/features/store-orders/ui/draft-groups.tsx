"use client";

import { useState } from "react";

import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { itemsLabel, money } from "@/features/store-portal/domain/format";

import { itemSupplierId, itemSupplierName, type StoreOrder, type StoreOrderItem } from "../domain/order";
import { QuantityStepper } from "./quantity-stepper";

interface DraftGroupsProps {
  order: StoreOrder;
  items: StoreOrderItem[];
  selected: Set<string>;
  onToggle: (itemId: string, checked: boolean) => void;
  onQuantity: (itemId: string, quantity: number) => void;
  onPrice: (itemId: string, price: number) => void;
  onRemove: (itemId: string) => void;
}

/** Order lines grouped by supplier; each line edits quantity and price in place. */
export function DraftGroups({ order, items, selected, onToggle, onQuantity, onPrice, onRemove }: DraftGroupsProps) {
  const groups = new Map<string, { name: string; items: StoreOrderItem[] }>();
  for (const item of items) {
    const supplierId = itemSupplierId(order, item);
    const group = groups.get(supplierId) ?? { name: itemSupplierName(order, item), items: [] };
    group.items.push(item);
    groups.set(supplierId, group);
  }

  return (
    <div className="flex flex-col gap-4">
      {[...groups.entries()].map(([supplierId, group]) => {
        const subtotal = group.items.reduce((sum, item) => sum + item.quantity * item.price, 0);
        return (
          <section key={supplierId} className="flex flex-col gap-1.5">
            <div className="flex items-baseline justify-between gap-3 px-1">
              <h3 className="truncate font-medium text-sm">{group.name}</h3>
              <span className="shrink-0 text-muted-foreground text-xs tabular-nums">
                {itemsLabel(group.items.length)} · {money(subtotal)}
              </span>
            </div>
            <ul className="flex flex-col divide-y rounded-lg border bg-card">
              {group.items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5 sm:flex-nowrap">
                  <Checkbox
                    checked={selected.has(item.id)}
                    onCheckedChange={(checked) => onToggle(item.id, checked === true)}
                    aria-label={`Выбрать ${item.name}`}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-sm">{item.name}</p>
                    <p className="truncate text-muted-foreground text-xs">{item.sku ?? "без артикула"}</p>
                  </div>
                  <QuantityStepper
                    value={item.quantity}
                    onChange={(quantity) => onQuantity(item.id, quantity)}
                    ariaLabel={item.name}
                  />
                  <PriceInput value={item.price} onChange={(price) => onPrice(item.id, price)} label={item.name} />
                  <span className="w-24 shrink-0 text-end font-medium text-sm tabular-nums">
                    {money(item.quantity * item.price)}
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    className="text-muted-foreground hover:text-destructive"
                    onClick={() => onRemove(item.id)}
                    aria-label={`Удалить ${item.name}`}
                  >
                    <Trash2 />
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/** Editable unit price that keeps the total live while the person types. */
function PriceInput({ value, onChange, label }: { value: number; onChange: (value: number) => void; label: string }) {
  // Пока поле в фокусе, показываем введённый текст; иначе — цену из стора, включая изменения извне.
  const [draft, setDraft] = useState<string | null>(null);
  const text = draft ?? String(value);

  const commit = (raw: string) => {
    const parsed = Number(raw);
    const next = Number.isFinite(parsed) ? Math.max(0, Math.round(parsed)) : value;
    setDraft(null);
    onChange(next);
  };

  return (
    <Input
      type="text"
      inputMode="numeric"
      value={text}
      onFocus={() => setDraft(String(value))}
      onBlur={() => commit(text)}
      onChange={(event) => {
        const next = event.target.value;
        if (!/^\d*$/.test(next)) return;
        setDraft(next);
        if (next !== "") onChange(Math.max(0, Math.round(Number(next))));
      }}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          commit(text);
          event.currentTarget.blur();
        }
      }}
      aria-label={`Цена: ${label}`}
      className="h-8 w-24 text-end font-medium tabular-nums"
    />
  );
}
