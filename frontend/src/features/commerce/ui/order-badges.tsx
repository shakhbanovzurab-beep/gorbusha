import { cn } from "cn";

import { Badge } from "@/components/ui/badge";

import { ORDER_STATUS_LABELS, ORDER_STATUS_STYLE, type OrderStatus, type PaymentStatus } from "../domain/orders";
import { paymentLabel, paymentStyle } from "./orders-format";

/** The order's stage as a coloured badge. */
export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  return (
    <Badge variant="outline" className={cn("font-normal", ORDER_STATUS_STYLE[status])}>
      {ORDER_STATUS_LABELS[status]}
    </Badge>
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
