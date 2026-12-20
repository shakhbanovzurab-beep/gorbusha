"use client";

import { AccountAvatar } from "@/components/account-avatar";
import { RowActionsDropdown } from "@/components/row-actions-dropdown";
import { Checkbox } from "@/components/ui/checkbox";
import { itemsLabel, money, shortDate, unitsLabel } from "@/features/store-portal/domain/format";
import { selectionState } from "@/hooks/use-row-selection";

import { type StoreOrder, storeOrderSupplierLabel, storeOrderTotal, storeOrderUnits } from "../domain/order";
import { StoreOrderStatusBadge, StorePaymentBadge } from "./order-badges";
import { deliveryLabel } from "./order-format";

type OrdersCardsProps = {
  orders: StoreOrder[];
  selected: Set<string>;
  onOpen: (order: StoreOrder) => void;
  onDelete: (order: StoreOrder) => void;
  onToggle: (order: StoreOrder, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
};

const timingLabel = (order: StoreOrder) => {
  if (order.expectedAt) return `ожидается ${shortDate(order.expectedAt)}`;
  if (order.status === "draft") return "не отправлен";
  return "срок не указан";
};

/** Закупки магазина карточками: на телефоне и планшете таблица из десяти колонок не помещается. */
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
                  <StoreOrderStatusBadge status={order.status} />
                </span>
                <span className="mt-2 flex items-center gap-2">
                  <AccountAvatar name={storeOrderSupplierLabel(order)} src={order.supplierAvatarUrl} />
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-sm">{storeOrderSupplierLabel(order)}</span>
                    <span className="block text-muted-foreground text-xs">{timingLabel(order)}</span>
                  </span>
                </span>
                <span className="mt-2 flex items-baseline justify-between gap-2">
                  <span className="truncate text-muted-foreground text-xs">
                    {itemsLabel(order.items.length)} · {order.items[0]?.name ?? "—"}
                  </span>
                  <span className="shrink-0 font-medium tabular-nums">{money(storeOrderTotal(order))}</span>
                </span>
                <span className="mt-2 flex flex-wrap items-center gap-1.5 border-t pt-2 text-xs">
                  <StorePaymentBadge payment={order.payment} />
                  <span className="text-muted-foreground">{deliveryLabel[order.delivery]}</span>
                  <span className="text-muted-foreground">· {shortDate(order.createdAt)}</span>
                </span>
              </button>
              <RowActionsDropdown
                actionsLabel={`Действия с заказом ${order.number}`}
                openLabel="Открыть"
                onOpen={() => onOpen(order)}
                deleteLabel={order.status === "draft" ? "Удалить черновик" : "Удалить заказ"}
                onDelete={() => onDelete(order)}
              />
            </div>
          </li>
        ))}
      </ul>

      <span className="sr-only">
        Всего {orders.length} заказов, {unitsLabel(orders.reduce((sum, order) => sum + storeOrderUnits(order), 0))}
      </span>
    </div>
  );
}
