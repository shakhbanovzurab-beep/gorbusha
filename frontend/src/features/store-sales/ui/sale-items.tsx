"use client";

import { useState } from "react";

import { Pencil } from "lucide-react";

import { Button } from "@/components/ui/button";
import { integer, itemsLabel, money } from "@/features/store-portal/domain/format";

import type { SaleItem, StoreSale } from "../domain/sale";
import type { SaleLineDraft } from "../domain/sale-lines";
import { SaleItemsEditor } from "./sale-items-editor";

/** Состав продажи; пока покупатель не заплатил, магазин может его изменить. */
export function SaleItems({
  sale,
  onItemsChange,
}: {
  sale: StoreSale;
  onItemsChange: (lines: SaleLineDraft[]) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const editable = sale.status === "pending";

  return (
    <section className="flex flex-col gap-2">
      <div className="flex min-h-8 items-center justify-between gap-3">
        <h3 className="font-medium text-sm">Состав · {itemsLabel(sale.items.length)}</h3>
        {editable && !editing ? (
          <Button type="button" variant="outline" size="sm" onClick={() => setEditing(true)}>
            <Pencil data-icon="inline-start" />
            Изменить
          </Button>
        ) : null}
      </div>
      {editable && editing ? (
        <SaleItemsEditor
          key={sale.items.map((item) => item.id).join()}
          sale={sale}
          onSave={onItemsChange}
          onClose={() => setEditing(false)}
        />
      ) : (
        <SaleItemList items={sale.items} />
      )}
      {editable ? null : (
        <p className="text-muted-foreground text-xs">Состав можно изменить, пока продажа ожидает оплаты.</p>
      )}
    </section>
  );
}

function SaleItemList({ items }: { items: SaleItem[] }) {
  return (
    <ul className="flex flex-col divide-y rounded-xl border">
      {items.map((item) => (
        <li key={item.id} className="flex items-start justify-between gap-4 px-3 py-2.5">
          <div className="min-w-0">
            <p className="font-medium text-sm">{item.name}</p>
            <p className="text-muted-foreground text-xs tabular-nums">
              {item.sku ? `${item.sku} · ` : ""}
              <span className="whitespace-nowrap">
                {integer(item.quantity)} × {money(item.price)}
              </span>
            </p>
          </div>
          <p className="shrink-0 font-medium text-sm tabular-nums">{money(item.quantity * item.price)}</p>
        </li>
      ))}
    </ul>
  );
}
