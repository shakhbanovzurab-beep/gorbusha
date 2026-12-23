import { countryName } from "@/features/prices/domain/places";

import type { OrderItem } from "../domain/orders";
import { integer, money } from "./orders-format";

/** The line items of one order. */
export function OrderItems({ items }: { items: OrderItem[] }) {
  return (
    <ul className="flex flex-col divide-y">
      {items.map((item) => (
        <li key={item.id} className="flex items-start justify-between gap-4 py-2.5">
          <div className="min-w-0">
            <p className="font-medium text-sm">{item.name}</p>
            <p className="text-muted-foreground text-xs tabular-nums">
              {item.country ? `${countryName(item.country)} · ` : ""}
              {item.sku ? `${item.sku} · ` : ""}
              {integer(item.quantity)} × {money(item.price)}
            </p>
          </div>
          <p className="shrink-0 font-medium text-sm tabular-nums">{money(item.quantity * item.price)}</p>
        </li>
      ))}
    </ul>
  );
}
