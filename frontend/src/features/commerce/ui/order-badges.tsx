import { cn } from "cn";

import { Badge } from "@/components/ui/badge";

import { ORDER_STATUS_LABELS, ORDER_STATUS_STYLE, type OrderStatus, type PaymentStatus } from "../domain/orders";
import { paymentLabel, paymentStyle } from "./orders-format";

const PILL_STYLE: Record<OrderStatus, string> = {
  sent: "border-sky-500/30 bg-sky-500/10 text-sky-600 dark:text-sky-400",
  processing: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  packed: "border-violet-500/30 bg-violet-500/10 text-violet-600 dark:text-violet-400",
  shipped: "border-blue-500/30 bg-blue-500/10 text-blue-600 dark:text-blue-400",
  delivered: "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  cancelled: "border-border bg-muted/50 text-muted-foreground",
};

/** The order's stage as a coloured badge. */
export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  return (
    <Badge variant="outline" className={cn("font-normal", ORDER_STATUS_STYLE[status])}>
      {ORDER_STATUS_LABELS[status]}
    </Badge>
  );
}

/** The order's stage as a large pill with a status dot for the sheet header. */
export function OrderStatusPill({ status }: { status: OrderStatus }) {
  return (
    <span
      className={cn(
        "inline-flex h-10 items-center gap-2 rounded-full border px-4 text-sm font-medium whitespace-nowrap",
        PILL_STYLE[status],
      )}
    >
      <span aria-hidden="true" className="size-2 rounded-full bg-current" />
      {ORDER_STATUS_LABELS[status]}
    </span>
  );
}

/** Paid or still waiting for the shop's payment. */
export function PaymentBadge({ payment }: { payment: PaymentStatus }) {
  return (
    <Badge variant="outline" className={cn("font-normal", paymentStyle[payment])}>
      {paymentLabel[payment]}
    </Badge>
  );
}
