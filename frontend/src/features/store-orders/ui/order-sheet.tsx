import { Sheet, SheetContent } from "@/components/ui/sheet";

import type { StoreOrder, StoreOrderStatus } from "../domain/order";
import {
  OrderActions,
  OrderHeader,
  OrderItems,
  OrderStatus,
  OrderSummary,
  OrderSupplier,
} from "./order-sheet-sections";

/** One purchase order: items, supplier, route and the actions the shop can take on it. */
export function OrderSheet({
  order,
  onOpenChange,
  onStatusChange,
  onRemove,
  onMessage,
}: {
  order: StoreOrder | null;
  onOpenChange: (open: boolean) => void;
  onStatusChange: (id: string, status: StoreOrderStatus) => void;
  onRemove: (id: string) => void;
  onMessage: (order: StoreOrder) => void;
}) {
  return (
    <Sheet open={order !== null} onOpenChange={onOpenChange}>
      <SheetContent showCloseButton={false} className="w-full gap-0 overflow-y-auto sm:max-w-2xl">
        {order ? (
          <>
            <OrderHeader order={order} />
            <div className="flex flex-col gap-6 p-5">
              <OrderSummary order={order} />
              <OrderItems order={order} />
              <OrderStatus order={order} />
              <OrderSupplier order={order} onMessage={() => onMessage(order)} />
              {order.comment ? (
                <section className="flex flex-col gap-1">
                  <h3 className="font-medium text-sm">Комментарий</h3>
                  <p className="text-muted-foreground text-sm">{order.comment}</p>
                </section>
              ) : null}
            </div>
            <OrderActions order={order} onStatusChange={onStatusChange} onRemove={onRemove} />
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
