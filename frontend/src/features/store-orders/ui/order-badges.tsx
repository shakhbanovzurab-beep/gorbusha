import { cn } from "cn";

import {
  STORE_ORDER_STATUS_LABELS,
  STORE_ORDER_STATUS_STYLE,
  type StoreOrderStatus,
  type StorePaymentStatus,
} from "../domain/order";
import { paymentLabel, paymentStyle } from "./order-format";

export function StoreOrderStatusBadge({ status, className }: { status: StoreOrderStatus; className?: string }) {
  return (
    <span
      className={cn("inline-flex rounded-md border px-1.5 py-0.5 text-xs", STORE_ORDER_STATUS_STYLE[status], className)}
    >
      {STORE_ORDER_STATUS_LABELS[status]}
    </span>
  );
}

export function StoreOrderStatusPill({ status }: { status: StoreOrderStatus }) {
  return (
    <span
      className={cn(
        "inline-flex h-10 items-center gap-2 rounded-full border px-4 text-sm font-medium whitespace-nowrap",
        STORE_ORDER_STATUS_STYLE[status],
      )}
    >
      <span aria-hidden="true" className="size-2 rounded-full bg-current" />
      {STORE_ORDER_STATUS_LABELS[status]}
    </span>
  );
}

export function StorePaymentBadge({ payment }: { payment: StorePaymentStatus }) {
  return (
    <span className={cn("inline-flex rounded-md border px-1.5 py-0.5 text-xs", paymentStyle[payment])}>
      {paymentLabel[payment]}
    </span>
  );
}
