import { CalendarClock, Package } from "lucide-react";

import { AccountAvatar } from "@/components/account-avatar";
import { PdfCopyLinkButton, PdfOpenButton } from "@/components/pdf-open-button";
import { SheetHeaderCard } from "@/components/sheet-header-card";

import type { Order } from "../domain/orders";
import { loadOrderInvoice } from "../model/orders";
import { OrderStatusPill } from "./order-badges";
import { createdLabel } from "./orders-format";

/** The supplier order sheet's top block: number, status, store and creation time. */
export function OrderHeader({ order }: { order: Order }) {
  return (
    <SheetHeaderCard
      icon={<Package />}
      title={`Заказ №${order.number}`}
      meta={
        <>
          <span className="inline-flex items-center gap-1.5">
            <CalendarClock className="size-4 shrink-0" aria-hidden="true" />
            Создан {createdLabel(order.createdAt)}
          </span>
          <span aria-hidden="true" className="size-1 rounded-full bg-muted-foreground/50" />
          <span className="inline-flex min-w-0 items-center gap-1.5">
            <AccountAvatar name={order.storeName} src={order.storeAvatarUrl} shape="circle" className="size-5" />
            <span className="truncate font-medium text-foreground/80">{order.storeName}</span>
          </span>
        </>
      }
      status={<OrderStatusPill status={order.status} />}
      action={
        <div className="flex items-center gap-2">
          <PdfOpenButton
            load={(request) => loadOrderInvoice(order.id, request)}
            label="Накладная PDF"
            errorMessage="Не удалось открыть накладную"
            className="h-10 rounded-xl border-foreground/15 bg-transparent px-4 hover:bg-muted/50 dark:border-foreground/15 dark:bg-transparent dark:hover:bg-muted/50"
          />
          <PdfCopyLinkButton
            load={(request) => loadOrderInvoice(order.id, request)}
            label="Скопировать ссылку на накладную"
            errorMessage="Не удалось скопировать ссылку"
            className="size-10 rounded-xl border-foreground/15 bg-transparent hover:bg-muted/50 dark:border-foreground/15 dark:bg-transparent dark:hover:bg-muted/50"
          />
        </div>
      }
    />
  );
}
