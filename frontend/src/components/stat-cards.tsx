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
    <div className={cn("grid gap-4 sm:grid-cols-2", columns === 3 ? "xl:grid-cols-3" : "xl:grid-cols-4", className)}>
      {items.map(({ key, label, value, hint, icon: Icon }) => (
        <Card key={key} className="gap-1.5 p-5 shadow-xs">
          <div className="flex items-center justify-between gap-2 text-muted-foreground text-sm">
            {label}
            {Icon ? <Icon className="size-4" aria-hidden="true" /> : null}
          </div>
          <p
            data-sensitive=""
            className={cn(
              "font-semibold tracking-tight tabular-nums",
              size === "compact" ? "text-xl" : "text-2xl",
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
