import { CalendarClock } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { PdfOpenButton } from "@/components/pdf-open-button";
import { SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

import type { Order } from "../domain/orders";
import { loadOrderInvoice } from "../model/orders";
import { OrderStatusBadge } from "./order-badges";
import { createdLabel } from "./orders-format";

/** The supplier order sheet's top block: number, status, store and creation time. */
export function OrderHeader({ order }: { order: Order }) {
  return (
    <SheetHeader className="gap-3 border-b p-5 pe-14">
      <div className="flex min-w-0 flex-wrap items-center gap-2.5">
        <SheetTitle className="font-semibold text-lg tracking-tight">Заказ {order.number}</SheetTitle>
        <OrderStatusBadge status={order.status} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <SheetDescription className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2">
          <span className="inline-flex min-w-0 items-center gap-2">
            <AccountAvatar name={order.storeName} src={order.storeAvatarUrl} className="size-7" />
            <span className="truncate font-medium text-foreground">{order.storeName}</span>
            {order.city ? <span className="truncate text-muted-foreground text-xs">· {order.city}</span> : null}
          </span>
          <span className="inline-flex items-center gap-1.5 text-muted-foreground text-xs">
            <CalendarClock className="size-3.5" aria-hidden="true" />
            Создан {createdLabel(order.createdAt)}
          </span>
        </SheetDescription>
        <PdfOpenButton
          load={() => loadOrderInvoice(order.id)}
          label="Накладная PDF"
          errorMessage="Не удалось открыть накладную"
          className="shrink-0"
        />
      </div>
    </SheetHeader>
  );
}
