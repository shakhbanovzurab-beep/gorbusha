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

export function StorePaymentBadge({ payment }: { payment: StorePaymentStatus }) {
  return (
    <span className={cn("inline-flex rounded-md border px-1.5 py-0.5 text-xs", paymentStyle[payment])}>
      {paymentLabel[payment]}
    </span>
  );
}
