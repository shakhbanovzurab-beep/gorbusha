import { cn } from "cn";
import { Check } from "lucide-react";

import { STORE_ORDER_STATUS_LABELS, STORE_ORDER_TIMELINE, type StoreOrderStatus } from "../domain/order";

/** The purchase order's route from draft to receipt; a cancelled order stops before it. */
export function StoreOrderTimeline({ status }: { status: StoreOrderStatus }) {
  if (status === "cancelled") {
    return (
      <div className="rounded-lg border border-dashed px-3 py-2.5 text-muted-foreground text-sm">
        {STORE_ORDER_STATUS_LABELS.cancelled}
      </div>
    );
  }
  const current = STORE_ORDER_TIMELINE.indexOf(status);
  return (
    <ol className="flex flex-col gap-0">
      {STORE_ORDER_TIMELINE.map((step, index) => {
        const done = index < current;
        const active = index === current;
        return (
          <li key={step} className="flex items-start gap-3">
            <span className="flex flex-col items-center">
              <span
                className={cn(
                  "flex size-5 shrink-0 items-center justify-center rounded-full border text-[10px]",
                  done && "border-emerald-500 bg-emerald-500 text-white",
                  active && "border-foreground bg-foreground text-background",
                  !done && !active && "text-muted-foreground",
                )}
              >
                {done ? <Check className="size-3" aria-hidden="true" /> : index + 1}
              </span>
              {index < STORE_ORDER_TIMELINE.length - 1 ? <span className="h-5 w-px bg-border" /> : null}
            </span>
            <span className={cn("pb-3 text-sm", active ? "font-medium" : "text-muted-foreground")}>
              {STORE_ORDER_STATUS_LABELS[step]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
