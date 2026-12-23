import { Boxes, CalendarClock, MessageSquare, Package } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { SheetHeaderCard, SheetMetaItem } from "@/components/sheet-header-card";
import { Button } from "@/components/ui/button";
import { SheetFooter } from "@/components/ui/sheet";
import { countryName } from "@/features/prices/domain/places";
import { integer, itemsLabel, moment, money, shortDate } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import {
  STORE_ORDER_NEXT,
  STORE_ORDER_NEXT_LABEL,
  type StoreOrder,
  type StoreOrderStatus,
  storeOrderTotal,
  storeOrderUnits,
} from "../domain/order";
import { StoreOrderStatusPill, StorePaymentBadge } from "./order-badges";
import { deliveryLabel } from "./order-format";
import { StoreOrderTimeline } from "./order-timeline";

/** The order number, supplier, status and dates at the top of the sheet. */
export function OrderHeader({ order }: { order: StoreOrder }) {
  return (
    <SheetHeaderCard
      icon={<Package />}
      title={
        <>
          Заказ <span className="whitespace-nowrap">№{order.number}</span>
        </>
      }
      meta={
        <>
          <SheetMetaItem>
            <CalendarClock className="size-4 shrink-0" aria-hidden="true" />
            Создан {moment(order.createdAt)}
          </SheetMetaItem>
          <SheetMetaItem>
            <AccountAvatar name={order.supplierName} src={order.supplierAvatarUrl} shape="circle" className="size-5" />
            <span className="truncate font-medium text-foreground/80">{order.supplierName}</span>
          </SheetMetaItem>
        </>
      }
      detail={
        order.expectedAt ? (
          <span className="inline-flex items-center gap-1.5 text-muted-foreground text-xs">
            <CalendarClock className="size-3.5" aria-hidden="true" />
            Ожидается {shortDate(order.expectedAt)}
          </span>
        ) : undefined
      }
      status={<StoreOrderStatusPill status={order.status} />}
    />
  );
}

/** The order total, units, payment and delivery in one block. */
export function OrderSummary({ order }: { order: StoreOrder }) {
  return (
    <div className="grid grid-cols-2 gap-4">
      <div className="flex flex-col gap-0.5">
        <span className="text-muted-foreground text-xs">Сумма заказа</span>
        <span className="font-semibold text-xl tabular-nums">{money(storeOrderTotal(order))}</span>
      </div>
      <div className="flex flex-col gap-0.5">
        <span className="text-muted-foreground text-xs">Товаров</span>
        <span className="font-semibold text-xl tabular-nums">{integer(storeOrderUnits(order))} шт.</span>
      </div>
      <div className="flex flex-col items-start gap-1">
        <span className="text-muted-foreground text-xs">Оплата</span>
        <StorePaymentBadge payment={order.payment} />
      </div>
      <div className="flex flex-col gap-0.5">
        <span className="text-muted-foreground text-xs">Доставка</span>
        <span className="font-medium text-sm">{deliveryLabel[order.delivery]}</span>
      </div>
    </div>
  );
}

/** What the supplier is shipping and at what price. */
export function OrderItems({ order }: { order: StoreOrder }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">Состав заказа · {itemsLabel(order.items.length)}</h3>
      <ul className="flex flex-col divide-y rounded-lg border">
        {order.items.map((item) => (
          <li key={item.id} className="flex items-start justify-between gap-4 px-3 py-2.5">
            <div className="min-w-0">
              <p className="font-medium text-sm">{item.name}</p>
              <p className="text-muted-foreground text-xs tabular-nums">
                {item.country ? `${countryName(item.country)} · ` : ""}
                {item.sku ?? "без артикула"} · {integer(item.quantity)} × {money(item.price)}
              </p>
            </div>
            <p className="shrink-0 font-medium text-sm tabular-nums">{money(item.quantity * item.price)}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The timeline plus the note the shop sees while the order waits for confirmation. */
export function OrderStatus({ order }: { order: StoreOrder }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="font-medium text-sm">Статус</h3>
      <StoreOrderTimeline status={order.status} />
      {order.status === "sent" ? (
        <p className="rounded-lg bg-muted/50 px-3 py-2 text-muted-foreground text-xs">
          Поставщик проверит состав и подтвердит заказ. Обычно это занимает до одного рабочего дня.
        </p>
      ) : null}
    </section>
  );
}

/** The supplier card and the two ways to reach them. */
export function OrderSupplier({ order, onMessage }: { order: StoreOrder; onMessage: () => void }) {
  return (
    <section className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-4">
      <h3 className="font-medium text-sm">Поставщик</h3>
      <div className="flex items-center gap-2">
        <AccountAvatar name={order.supplierName} src={order.supplierAvatarUrl} />
        <p className="text-sm">{order.supplierName}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" size="sm" onClick={onMessage}>
          <MessageSquare />
          Написать поставщику
        </Button>
        <Button asChild variant="ghost" size="sm">
          <Link href={`/store/products?supplier=${order.supplierId}`}>
            <Boxes />
            Каталог поставщика
          </Link>
        </Button>
      </div>
    </section>
  );
}

/** The actions available for the current status: the next step, cancelling or deleting a draft. */
export function OrderActions({
  order,
  onStatusChange,
  onRemove,
}: {
  order: StoreOrder;
  onStatusChange: (id: string, status: StoreOrderStatus) => void;
  onRemove: (id: string) => void;
}) {
  const next = STORE_ORDER_NEXT[order.status];
  const canCancel = order.status === "sent" || order.status === "processing" || order.status === "packed";
  if (!next && !canCancel) return null;

  return (
    <SheetFooter className="border-t p-5">
      {next ? (
        <Button type="button" onClick={() => onStatusChange(order.id, next)}>
          {STORE_ORDER_NEXT_LABEL[order.status]}
        </Button>
      ) : null}
      {order.status === "draft" ? (
        <Button
          type="button"
          variant="outline"
          className="text-destructive hover:text-destructive"
          onClick={() => onRemove(order.id)}
        >
          Удалить черновик
        </Button>
      ) : null}
      {canCancel ? (
        <Button
          type="button"
          variant="outline"
          className="text-destructive hover:text-destructive"
          onClick={() => onStatusChange(order.id, "cancelled")}
        >
          Отменить заказ
        </Button>
      ) : null}
    </SheetFooter>
  );
}
