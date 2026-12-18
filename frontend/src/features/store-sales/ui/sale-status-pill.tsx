import { cn } from "cn";
import { Check, Clock3, Undo2 } from "lucide-react";

import { SALE_STATUS_LABELS, type SaleStatus } from "../domain/sale";

const PILL: Record<SaleStatus, { icon: typeof Check; tone: string }> = {
  paid: {
    icon: Check,
    tone: "border-sky-500/30 bg-sky-500/10 text-sky-600 dark:text-sky-400",
  },
  pending: {
    icon: Clock3,
    tone: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
  refunded: {
    icon: Undo2,
    tone: "border-border bg-muted/50 text-muted-foreground",
  },
};

/** The sale's status as a large pill with its state icon. */
export function SaleStatusPill({ status }: { status: SaleStatus }) {
  const { icon: Icon, tone } = PILL[status];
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
