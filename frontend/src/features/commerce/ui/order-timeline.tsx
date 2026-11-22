import { cn } from "cn";

import { ORDER_STATUS_LABELS, ORDER_TIMELINE, type OrderStatus } from "../domain/orders";

/** The order's path from a new request to delivery, or its cancellation. */
export function OrderTimeline({ status }: { status: OrderStatus }) {
  if (status === "cancelled") {
    return (
      <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-destructive text-sm">
        Заказ отменён магазином
      </div>
    );
  }

  const activeIndex = ORDER_TIMELINE.indexOf(status);
  return (
    <ol className="flex flex-col">
      {ORDER_TIMELINE.map((step, index) => {
        const done = index < activeIndex;
        const current = index === activeIndex;
        return (
          <li key={step} className="flex gap-3">
            <span className="flex flex-col items-center">
              <span
                className={cn(
                  "mt-1 size-2.5 shrink-0 rounded-full",
                  done || current ? "bg-primary" : "bg-muted-foreground/25",
                  current && "ring-4 ring-primary/15",
                )}
                aria-hidden="true"
              />
              {index < ORDER_TIMELINE.length - 1 ? (
                <span className={cn("min-h-5 w-px flex-1", done ? "bg-primary/50" : "bg-border")} aria-hidden="true" />
              ) : null}
            </span>
            <p className={cn("pb-4 text-sm", current && "font-medium", !done && !current && "text-muted-foreground")}>
              {ORDER_STATUS_LABELS[step]}
            </p>
          </li>
        );
      })}
    </ol>
  );
}
