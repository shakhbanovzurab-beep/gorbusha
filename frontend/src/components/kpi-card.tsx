import type { ReactNode } from "react";

import { cn } from "cn";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { Card } from "@/components/ui/card";

const PERCENT = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

/** A dashboard number with its caption and note. */
export function KpiCard({
  label,
  value,
  note,
  accent,
}: {
  label: string;
  value: string;
  note: ReactNode;
  accent?: boolean;
}) {
  return (
    <Card className="min-w-0 gap-1 p-3.5 shadow-xs sm:gap-1.5 sm:p-5">
      <p className="truncate text-muted-foreground text-sm">{label}</p>
      {/* Значение размывается целиком в режиме стримера (CSS по data-sensitive, слайс настроек). */}
      <p
        data-sensitive=""
        className={cn(
          "truncate font-semibold text-xl tabular-nums sm:text-3xl tracking-tight",
          accent && "text-orange-500 dark:text-orange-400",
        )}
      >
        {value}
      </p>
      <div className="min-h-5">{note}</div>
    </Card>
  );
}

/** A green/red change against the previous period, or a dash without history. */
export function KpiDelta({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted-foreground text-xs">—</span>;
  const positive = value >= 0;
  const Icon = positive ? ArrowUpRight : ArrowDownRight;
  return (
    <span
      data-sensitive=""
      className={cn(
        "flex items-center gap-0.5 font-medium text-sm",
        positive ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
      {positive ? "+" : ""}
      {PERCENT.format(value)}%
    </span>
  );
}
