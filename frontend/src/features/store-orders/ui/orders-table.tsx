import { ChevronRight } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { OrdersTableHeader } from "@/components/orders-table-header";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { itemsLabel, money, shortDate, unitsLabel } from "@/features/store-portal/domain/format";

import { type StoreOrder, storeOrderSupplierLabel, storeOrderTotal, storeOrderUnits } from "../domain/order";
import { StoreOrderStatusBadge, StorePaymentBadge } from "./order-badges";
import { deliveryLabel } from "./order-format";

const timingLabel = (order: StoreOrder) => {
  if (order.expectedAt) return `ожидается ${shortDate(order.expectedAt)}`;
  if (order.status === "draft") return "не отправлен";
  return "срок не указан";
};

/** The shop's purchase orders: one row per supplier order, opened in the side panel. */
export function OrdersTable({ orders, onOpen }: { orders: StoreOrder[]; onOpen: (order: StoreOrder) => void }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table className="min-w-[980px]">
        <OrdersTableHeader partyLabel="Поставщик" />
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
                  <AccountAvatar name={storeOrderSupplierLabel(order)} src={order.supplierAvatarUrl} />
                  <div className="min-w-0">
                    <p className="truncate font-medium">{storeOrderSupplierLabel(order)}</p>
                    <p className="text-muted-foreground text-xs">{timingLabel(order)}</p>
                  </div>
                </div>
              </TableCell>
              <TableCell className="max-w-56 px-3 py-2.5">
                <p className="text-sm">{itemsLabel(order.items.length)}</p>
                <p className="truncate text-muted-foreground text-xs" title={order.items[0]?.name}>
                  {order.items[0]?.name}
                  {order.items.length > 1 ? ` и ещё ${order.items.length - 1}` : ""}
                </p>
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end font-medium tabular-nums">
                {money(storeOrderTotal(order))}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <StorePaymentBadge payment={order.payment} />
              </TableCell>
              <TableCell className="px-3 py-2.5 text-muted-foreground">{deliveryLabel[order.delivery]}</TableCell>
              <TableCell className="whitespace-nowrap px-3 py-2.5 text-muted-foreground">
                {shortDate(order.createdAt)}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <StoreOrderStatusBadge status={order.status} />
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <span className="sr-only">
        Всего {orders.length} заказов, {unitsLabel(orders.reduce((sum, order) => sum + storeOrderUnits(order), 0))}
      </span>
    </div>
  );
}
