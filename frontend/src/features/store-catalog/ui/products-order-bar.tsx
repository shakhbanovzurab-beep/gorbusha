import { ArrowRight, ShoppingCart } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  type StoreOrder,
  storeOrderSupplierLabel,
  storeOrderTotal,
  storeOrderUnits,
} from "@/features/store-orders/domain/order";
import { integer, itemsLabel, money } from "@/features/store-portal/domain/format";

/** The live order strip while browsing: what is already in the draft, without leaving the catalogue. */
export function ProductsOrderBar({ order, onOpen }: { order: StoreOrder | null; onOpen: () => void }) {
  if (!order || order.items.length === 0) return null;
  return (
    <div
      data-floating-bar
      className="fixed bottom-(--panel-dock) left-1/2 z-30 flex w-[min(34rem,calc(100vw-2rem))] md:w-[min(34rem,calc(100vw-8rem))] -translate-x-1/2 items-center gap-3 rounded-xl border bg-background/95 p-2.5 shadow-lg backdrop-blur"
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-foreground text-background">
        <ShoppingCart className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-sm">
          {itemsLabel(order.items.length)} · {integer(storeOrderUnits(order))} шт.
        </p>
        <p className="truncate text-muted-foreground text-xs">
          {storeOrderSupplierLabel(order)} · {money(storeOrderTotal(order))}
        </p>
      </div>
      <Button type="button" size="sm" onClick={onOpen}>
        Открыть заказ
        <ArrowRight className="rtl:-scale-x-100" />
      </Button>
    </div>
  );
}
