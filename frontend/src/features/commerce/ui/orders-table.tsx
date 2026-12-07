import { ChevronRight } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { OrdersTableHeader } from "@/components/orders-table-header";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";

import { type Order, orderTotal, orderUnits } from "../domain/orders";
import { OrderStatusBadge, PaymentBadge } from "./order-badges";
import { createdShort, deliveryLabel, integer, itemsLabel, money } from "./orders-format";

/** The incoming order queue: one row per shop order, opened in the side panel. */
export function OrdersTable({ orders, onOpen }: { orders: Order[]; onOpen: (order: Order) => void }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[980px]">
        <OrdersTableHeader partyLabel="Магазин" />
        <TableBody>
          {orders.map((order) => (
            <TableRow
              key={order.id}
              tabIndex={0}
              onClick={() => onOpen(order)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onOpen(order);
                }
              }}
              className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none"
            >
              <TableCell className="px-4 py-2.5 font-medium tabular-nums">{order.number}</TableCell>
              <TableCell className="px-3 py-2.5">
                <div className="flex items-center gap-2">
                  <AccountAvatar name={order.storeName} src={order.storeAvatarUrl} />
                  <div className="min-w-0">
                    <p className="truncate font-medium">{order.storeName}</p>
                    <p className="text-muted-foreground text-xs">{order.city}</p>
                  </div>
                </div>
              </TableCell>
              <TableCell className="max-w-64 px-3 py-2.5">
                <p className="text-sm">{itemsLabel(order.items.length)}</p>
                <p className="truncate text-muted-foreground text-xs" title={order.items[0]?.name}>
                  {order.items[0]?.name}
                  {order.items.length > 1 ? ` и ещё ${order.items.length - 1}` : ""}
                </p>
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end font-medium tabular-nums">
                {money(orderTotal(order))}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <PaymentBadge payment={order.payment} />
              </TableCell>
              <TableCell className="px-3 py-2.5 text-muted-foreground">{deliveryLabel[order.delivery]}</TableCell>
              <TableCell className="px-3 py-2.5 text-muted-foreground">{createdShort(order.createdAt)}</TableCell>
              <TableCell className="px-3 py-2.5">
                <OrderStatusBadge status={order.status} />
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <span className="sr-only">
        Всего {orders.length} заказов, {integer(orders.reduce((sum, order) => sum + orderUnits(order), 0))} товаров
      </span>
    </div>
  );
}
