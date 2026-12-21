"use client";

import { AccountAvatar } from "@/components/account-avatar";
import { RowActionsDropdown } from "@/components/row-actions-dropdown";
import { Checkbox } from "@/components/ui/checkbox";
import { selectionState } from "@/hooks/use-row-selection";

import { type Order, orderTotal } from "../domain/orders";
import { loadOrderInvoice } from "../model/orders";
import { OrderStatusBadge, PaymentBadge } from "./order-badges";
import { createdShort, deliveryLabel, integer, itemsLabel, money } from "./orders-format";

type OrdersCardsProps = {
  orders: Order[];
  selected: Set<string>;
  onOpen: (order: Order) => void;
  onDelete: (order: Order) => void;
  onToggle: (order: Order, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
};

/** Те же заказы магазинов, что и в таблице, — карточками для телефона и планшета. */
export function OrdersCards({ orders, selected, onOpen, onDelete, onToggle, onToggleAll }: OrdersCardsProps) {
  const allSelected = orders.length > 0 && orders.every((order) => selected.has(order.id));
  const someSelected = orders.some((order) => selected.has(order.id));

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-3 rounded-xl border bg-card px-3 py-2">
        <span className="flex items-center gap-2 text-sm">
          <Checkbox
            checked={selectionState(allSelected, someSelected)}
            onCheckedChange={(value) => onToggleAll(value === true)}
            aria-label="Выбрать все заказы"
          />
          Выбрать все
        </span>
        <span className="text-muted-foreground text-xs tabular-nums">{orders.length} заказов</span>
      </div>

      <ul className="flex flex-col gap-2">
        {orders.map((order) => (
          <li
            key={order.id}
            data-selected={selected.has(order.id)}
            className="rounded-xl border bg-card p-3 data-[selected=true]:bg-muted/30"
          >
            <div className="flex items-start gap-2.5">
              <Checkbox
                checked={selected.has(order.id)}
                onCheckedChange={(value) => onToggle(order, value === true)}
                aria-label={`Выбрать заказ ${order.number}`}
                className="mt-1 shrink-0"
              />
              <button
                type="button"
                onClick={() => onOpen(order)}
                className="min-w-0 flex-1 text-start focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                <span className="flex flex-wrap items-start justify-between gap-2">
                  <span className="whitespace-nowrap font-medium tabular-nums">{order.number}</span>
                  <OrderStatusBadge status={order.status} />
                </span>
                <span className="mt-2 flex items-center gap-2">
                  <AccountAvatar name={order.storeName} src={order.storeAvatarUrl} />
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-sm">{order.storeName}</span>
                    <span className="block text-muted-foreground text-xs">{order.city}</span>
                  </span>
                </span>
                <span className="mt-2 flex items-baseline justify-between gap-2">
                  <span className="truncate text-muted-foreground text-xs">
                    {itemsLabel(order.items.length)} · {order.items[0]?.name ?? "—"}
                  </span>
                  <span className="shrink-0 font-medium tabular-nums">{money(orderTotal(order))}</span>
                </span>
                <span className="mt-2 flex flex-wrap items-center gap-1.5 border-t pt-2 text-xs">
                  <PaymentBadge payment={order.payment} />
                  <span className="text-muted-foreground">{deliveryLabel[order.delivery]}</span>
                  <span className="text-muted-foreground">· {createdShort(order.createdAt)}</span>
                </span>
              </button>
              <RowActionsDropdown
                actionsLabel={`Действия с заказом ${order.number}`}
                openLabel="Открыть"
                onOpen={() => onOpen(order)}
                pdf={{
                  load: (request) => loadOrderInvoice(order.id, request),
                  label: "Накладная PDF",
                  copyLabel: "Скопировать ссылку на накладную",
                  errorMessage: "Не удалось открыть накладную",
                }}
                deleteLabel="Удалить заказ"
                onDelete={() => onDelete(order)}
              />
            </div>
          </li>
        ))}
      </ul>

      <span className="sr-only">
        Всего {orders.length} заказов, {integer(orders.reduce((sum, order) => sum + orderTotalUnits(order), 0))} товаров
      </span>
    </div>
  );
}

const orderTotalUnits = (order: Order) => order.items.reduce((sum, item) => sum + item.quantity, 0);
