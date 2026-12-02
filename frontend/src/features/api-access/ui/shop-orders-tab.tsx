import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";

import type { ApiAccount } from "../domain/contract";
import {
  NEXT_ACTION,
  NEXT_STATUS,
  STATUS_LABELS,
  type ShopBotOrder,
  type ShopBotStatus,
} from "../domain/shop-bot";
import { showActionError } from "../model/use-api-access";
import { useShopBotActions, useShopBotOrders } from "../model/use-shop-bot";

const FILTERS: { value: string; label: string }[] = [
  { value: "all", label: "Все" },
  { value: "new", label: "Новые" },
  { value: "confirmed", label: "Подтверждённые" },
  { value: "packed", label: "Собранные" },
  { value: "shipped", label: "Отправленные" },
  { value: "done", label: "Завершённые" },
  { value: "cancelled", label: "Отменённые" },
];

const money = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

/** Заявки витрины: менеджер ведёт их из кабинета, клиент получает статус в Telegram. */
export function ShopOrdersTab({ account }: { account: ApiAccount }) {
  const [status, setStatus] = useState("all");
  const orders = useShopBotOrders(account, status);
  const actions = useShopBotActions(account, showActionError);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted-foreground text-sm">
          Заявки из Telegram-витрины. Это не заказы поставщику и не продажи.
        </p>
        <NativeSelect
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          aria-label="Статус заявки"
        >
          {FILTERS.map((item) => (
            <NativeSelectOption key={item.value} value={item.value}>
              {item.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>

      {orders.isPending ? <Skeleton className="h-40 w-full" /> : null}
      {orders.isError ? (
        <p className="text-muted-foreground text-sm">Не удалось получить заявки.</p>
      ) : null}
      {orders.data && orders.data.items.length === 0 ? (
        <div className="rounded-xl border border-dashed p-6 text-center">
          <p className="font-medium text-sm">Заявок пока нет</p>
          <p className="mt-1 text-muted-foreground text-xs">
            Они появятся здесь, когда покупатель оформит заказ в боте.
          </p>
        </div>
      ) : null}

      <div className="flex flex-col gap-3">
        {orders.data?.items.map((order) => (
          <OrderCard
            key={order.id}
            order={order}
            pending={actions.changeStatus.isPending}
            onStatus={(next) => actions.changeStatus.mutate({ id: order.id, status: next })}
          />
        ))}
      </div>
    </div>
  );
}

function OrderCard({
  order,
  pending,
  onStatus,
}: {
  order: ShopBotOrder;
  pending: boolean;
  onStatus: (status: ShopBotStatus) => void;
}) {
  const next = NEXT_STATUS[order.status];
  return (
    <article className="flex flex-col gap-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-col gap-0.5">
          <span className="flex flex-wrap items-center gap-2 font-medium text-sm">
            {order.number}
            <Badge variant="secondary" className="font-normal">
              {STATUS_LABELS[order.status]}
            </Badge>
          </span>
          <span className="text-muted-foreground text-xs">
            {new Date(order.createdAt).toLocaleString("ru-RU")}
          </span>
        </div>
        <span className="font-semibold text-sm">
          {money.format(order.total)} {order.currency === "RUB" ? "₽" : order.currency}
        </span>
      </div>

      <dl className="grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground text-xs">Клиент</dt>
          <dd>{order.customerName}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">Телефон</dt>
          <dd>{order.phone}</dd>
        </div>
        {order.address ? (
          <div className="sm:col-span-2">
            <dt className="text-muted-foreground text-xs">Адрес</dt>
            <dd>{order.address}</dd>
          </div>
        ) : null}
      </dl>

      <ul className="flex flex-col gap-1 rounded-lg bg-muted/30 p-3 text-sm">
        {order.items.map((item) => (
          <li key={`${item.sku}-${item.name}`} className="flex justify-between gap-3">
            <span>
              {item.name} × {item.quantity}
            </span>
            <span className="shrink-0 text-muted-foreground">
              {money.format(item.total)} ₽
            </span>
          </li>
        ))}
      </ul>

      {next || order.status !== "cancelled" ? (
        <div className="flex flex-wrap gap-2">
          {next ? (
            <Button size="sm" disabled={pending} onClick={() => onStatus(next)}>
              {NEXT_ACTION[order.status]}
            </Button>
          ) : null}
          {order.status !== "done" && order.status !== "cancelled" ? (
            <Button
              size="sm"
              variant="outline"
              disabled={pending}
              onClick={() => onStatus("cancelled")}
            >
              Отменить
            </Button>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
