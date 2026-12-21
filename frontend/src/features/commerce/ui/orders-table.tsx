import { ChevronRight } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { OrdersTableHeader } from "@/components/orders-table-header";
import { PdfCopyLinkMenuItem, PdfOpenMenuItem } from "@/components/pdf-open-button";
import { RowContextMenu } from "@/components/row-context-menu";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { useIsMobile } from "@/hooks/use-mobile";
import { selectionState } from "@/hooks/use-row-selection";

import { type Order, orderTotal, orderUnits } from "../domain/orders";
import { loadOrderInvoice } from "../model/orders";
import { OrderStatusBadge, PaymentBadge } from "./order-badges";
import { OrdersCards } from "./orders-cards";
import { createdShort, deliveryLabel, integer, itemsLabel, money } from "./orders-format";

/** The incoming order queue: one row per shop order, opened in the side panel. */
export function OrdersTable({
  orders,
  selected,
  onOpen,
  onDelete,
  onToggle,
  onToggleAll,
}: {
  orders: Order[];
  selected: Set<string>;
  onOpen: (order: Order) => void;
  onDelete: (order: Order) => void;
  onToggle: (order: Order, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
}) {
  const mobile = useIsMobile();
  const allSelected = orders.length > 0 && orders.every((order) => selected.has(order.id));
  const someSelected = orders.some((order) => selected.has(order.id));
  if (mobile) {
    return (
      <OrdersCards
        orders={orders}
        selected={selected}
        onOpen={onOpen}
        onDelete={onDelete}
        onToggle={onToggle}
        onToggleAll={onToggleAll}
      />
    );
  }
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[1020px]">
        <OrdersTableHeader
          partyLabel="Магазин"
          leading={
            <Checkbox
              checked={selectionState(allSelected, someSelected)}
              onCheckedChange={(value) => onToggleAll(value === true)}
              aria-label="Выбрать все заказы"
            />
          }
        />
        <TableBody>
          {orders.map((order) => (
            <RowContextMenu
              key={order.id}
              onOpen={() => onOpen(order)}
              onDelete={() => onDelete(order)}
              deleteLabel="Удалить заказ"
              actions={
                <>
                  <PdfOpenMenuItem
                    load={(request) => loadOrderInvoice(order.id, request)}
                    label="Накладная PDF"
                    errorMessage="Не удалось открыть накладную"
                  />
                  <PdfCopyLinkMenuItem
                    load={(request) => loadOrderInvoice(order.id, request)}
                    label="Скопировать ссылку на накладную"
                    errorMessage="Не удалось скопировать ссылку"
                  />
                </>
              }
            >
              <TableRow
                data-selected={selected.has(order.id)}
                tabIndex={0}
                onClick={() => onOpen(order)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onOpen(order);
                  }
                }}
                className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none data-[selected=true]:bg-muted/30"
              >
                <TableCell className="px-3 py-2.5" onClick={(event) => event.stopPropagation()}>
                  <Checkbox
                    checked={selected.has(order.id)}
                    onCheckedChange={(value) => onToggle(order, value === true)}
                    aria-label={`Выбрать заказ ${order.number}`}
                  />
                </TableCell>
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
            </RowContextMenu>
          ))}
        </TableBody>
      </Table>
      <span className="sr-only">
        Всего {orders.length} заказов, {integer(orders.reduce((sum, order) => sum + orderUnits(order), 0))} товаров
      </span>
    </div>
  );
}
