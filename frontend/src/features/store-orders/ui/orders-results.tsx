"use client";

import { ShoppingCart } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { StoreOrder } from "../domain/order";
import { OrdersTable } from "./orders-table";

/** The purchase orders list area: empty state or the selectable table. */
export function StoreOrdersResults({
  orders,
  selected,
  onOpen,
  onDelete,
  onToggle,
  onToggleAll,
  onReset,
}: {
  orders: StoreOrder[];
  selected: Set<string>;
  onOpen: (order: StoreOrder) => void;
  onDelete: (order: StoreOrder) => void;
  onToggle: (order: StoreOrder, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
  onReset: () => void;
}) {
  if (orders.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <ShoppingCart className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">Заказы не найдены</p>
          <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
        </div>
        <Button type="button" variant="outline" onClick={onReset}>
          Сбросить фильтры
        </Button>
      </div>
    );
  }
  return (
    <OrdersTable
      orders={orders}
      selected={selected}
      onOpen={onOpen}
      onDelete={onDelete}
      onToggle={onToggle}
      onToggleAll={onToggleAll}
    />
  );
}
