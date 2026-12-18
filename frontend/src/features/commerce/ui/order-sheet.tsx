import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetFooter } from "@/components/ui/sheet";

import { ORDER_NEXT, ORDER_NEXT_LABEL, type Order, type OrderStatus, orderTotal, orderUnits } from "../domain/orders";
import { PaymentBadge } from "./order-badges";
import { OrderItems } from "./order-items";
import { OrderHeader } from "./order-sheet-header";
import { OrderStoreCard } from "./order-store-card";
import { OrderTimeline } from "./order-timeline";
import { deliveryLabel, integer, money } from "./orders-format";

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
      <SheetContent
        showCloseButton={false}
        className="gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-4xl"
      >
        {order ? (
          <>
            <OrderHeader order={order} />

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

              <OrderStoreCard order={order} />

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
