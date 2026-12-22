import type { ReactNode } from "react";

import { cn } from "cn";
import type { LucideIcon } from "lucide-react";

import { Card } from "@/components/ui/card";

export interface StatCardItem {
  key: string;
  label: string;
  value: string;
  hint?: ReactNode;
  icon?: LucideIcon;
}

/**
 * Ряд карточек с ключевыми числами: подпись, значение подсказка и иконка. Один и тот же ряд используют
 * дашборды, каталог и заказы, поэтому разметка живёт здесь, а не повторяется в каждой витрине.
 */
export function StatCards({
  items,
  columns = 4,
  size = "default",
  className,
}: {
  items: StatCardItem[];
  columns?: 3 | 4;
  size?: "default" | "compact";
  className?: string;
}) {
  return (
    <div
      className={cn("grid grid-cols-2 gap-2 sm:gap-4", columns === 3 ? "xl:grid-cols-3" : "xl:grid-cols-4", className)}
    >
      {items.map(({ key, label, value, hint, icon: Icon }) => (
        <Card key={key} className="min-w-0 gap-1 p-3.5 shadow-xs sm:gap-1.5 sm:p-5">
          <div className="flex items-center justify-between gap-2 text-muted-foreground text-sm">
            <span className="min-w-0 truncate">{label}</span>
            {Icon ? <Icon className="size-4 shrink-0" aria-hidden="true" /> : null}
          </div>
          <p
            data-sensitive=""
            className={cn(
              "truncate font-semibold text-xl tracking-tight tabular-nums",
              size === "compact" ? null : "sm:text-2xl",
              value === "—" && "text-muted-foreground",
            )}
          >
            {value}
          </p>
          {hint ? (
            <p className={cn("text-muted-foreground text-xs", size === "compact" && "tabular-nums")}>{hint}</p>
          ) : null}
        </Card>
      ))}
    </div>
  );
}
