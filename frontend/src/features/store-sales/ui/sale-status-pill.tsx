import { cn } from "cn";

import { SALE_STATUS_LABELS, type SaleStatus } from "../domain/sale";
import { SALE_STATUS_LOOK } from "./sale-status-look";

/** The sale's status as a large pill with its state icon. */
export function SaleStatusPill({ status }: { status: SaleStatus }) {
  const { icon: Icon, tone } = SALE_STATUS_LOOK[status];
  return (
    <span
      className={cn(
        "inline-flex h-10 items-center gap-2 rounded-full border px-4 text-sm font-medium whitespace-nowrap",
        tone,
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {SALE_STATUS_LABELS[status]}
    </span>
  );
}
