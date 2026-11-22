import { cn } from "cn";

import { Card } from "@/components/ui/card";

import { type RevenueDimension, type RevenueFilters, type RevenuePeriod, revenueStructure } from "../model/revenue";
import { money } from "./format";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const compact = (value: number) => COMPACT.format(value);

/** One revenue breakdown card: people, departments or directions, largest first. */
export function RevenueBreakdown({
  title,
  dimension,
  period,
  filters,
  now,
  className,
}: {
  title: string;
  dimension: RevenueDimension;
  period: RevenuePeriod;
  filters: RevenueFilters;
  now: Date;
  className?: string;
}) {
  const rows = revenueStructure(period, filters, dimension, now);
  const max = rows[0]?.amount ?? 0;

  return (
    <Card className={cn("flex flex-col gap-4 p-5 shadow-xs", className)}>
      <h2 className="font-medium text-sm">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-muted-foreground text-sm">Нет данных за выбранный период и фильтры.</p>
      ) : (
        <ul className="flex flex-1 flex-col justify-between">
          {rows.map((row) => {
            const ratio = max > 0 ? row.amount / max : 0;
            return (
              <li key={row.key} className="flex items-center gap-3 py-1.5">
                <span className="w-32 shrink-0 truncate text-sm" title={row.label}>
                  {row.label}
                </span>
                <span className="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-muted">
                  <span
                    className="block h-full rounded-full bg-foreground"
                    style={{ width: `${ratio * 100}%`, opacity: 0.18 + 0.72 * ratio }}
                  />
                </span>
                <span className="w-16 shrink-0 text-end text-xs tabular-nums" title={money(row.amount)}>
                  {compact(row.amount)}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
