import { MapPin, Phone } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";

import { ORDER_NEXT, ORDER_NEXT_LABEL, type Order, type OrderStatus, orderTotal, orderUnits } from "../domain/orders";
import { OrderStatusBadge, PaymentBadge } from "./order-badges";
import { OrderItems } from "./order-items";
import { OrderTimeline } from "./order-timeline";
import { createdLabel, deliveryLabel, integer, money } from "./orders-format";

/** One shop order with its items, timeline and the next-step actions. */
export function OrderSheet({
  order,
  onOpenChange,
  onStatusChange,
}: {
  order: Order | null;
  onOpenChange: (open: boolean) => void;
  onStatusChange: (id: string, status: OrderStatus) => void;
}) {
  const next = order ? ORDER_NEXT[order.status] : null;
  const canCancel = order
    ? order.status === "sent" || order.status === "processing" || order.status === "packed"
    : false;

  return (
    <Sheet open={order !== null} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-lg">
        {order ? (
          <>
            <SheetHeader className="gap-3 border-b p-5 pe-12">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <SheetTitle>Заказ {order.number}</SheetTitle>
                  <SheetDescription className="flex items-center gap-2">
                    <AccountAvatar name={order.storeName} src={order.storeAvatarUrl} className="size-6" />
                    {order.storeName} · {order.city}
                  </SheetDescription>
                </div>
                <OrderStatusBadge status={order.status} />
              </div>
              <p className="text-muted-foreground text-xs">Создан {createdLabel(order.createdAt)}</p>
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <div className="grid grid-cols-2 gap-4">
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Сумма заказа</span>
                  <span className="font-semibold text-xl tabular-nums">{money(orderTotal(order))}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Товаров</span>
                  <span className="font-semibold text-xl tabular-nums">{integer(orderUnits(order))} шт.</span>
                </div>
                <div className="flex flex-col items-start gap-1">
                  <span className="text-muted-foreground text-xs">Оплата</span>
                  <PaymentBadge payment={order.payment} />
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Доставка</span>
                  <span className="font-medium text-sm">{deliveryLabel[order.delivery]}</span>
                </div>
              </div>

              <section className="flex flex-col gap-2">
                <h3 className="font-medium text-sm">Состав заказа</h3>
                <OrderItems items={order.items} />
              </section>

              <section className="flex flex-col gap-3">
                <h3 className="font-medium text-sm">Статус</h3>
                <OrderTimeline status={order.status} />
              </section>

              <section className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-4">
                <h3 className="font-medium text-sm">Магазин</h3>
                <p className="text-sm">{order.contact}</p>
                <a
                  href={`tel:${order.phone.replace(/[^\d+]/g, "")}`}
                  className="flex items-center gap-2 text-sm hover:underline"
                >
                  <Phone className="size-4 text-muted-foreground" aria-hidden="true" />
                  {order.phone}
                </a>
                <p className="flex items-center gap-2 text-muted-foreground text-sm">
                  <MapPin className="size-4" aria-hidden="true" />
                  {order.city}
                </p>
              </section>

              {order.comment ? (
                <section className="flex flex-col gap-1">
                  <h3 className="font-medium text-sm">Комментарий</h3>
                  <p className="text-muted-foreground text-sm">{order.comment}</p>
                </section>
              ) : null}
            </div>

            {next || canCancel ? (
              <SheetFooter className="border-t p-5">
                {next ? (
                  <Button type="button" onClick={() => onStatusChange(order.id, next)}>
                    {ORDER_NEXT_LABEL[order.status]}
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
            ) : null}
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
