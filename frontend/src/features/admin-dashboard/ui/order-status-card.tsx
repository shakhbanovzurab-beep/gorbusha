import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { StatusRow } from "../model/ecosystem-types";

/** One order flow by stage: how many orders and how much money sit at each step. */
export function OrderStatusCard({
  title,
  description,
  rows,
}: {
  title: string;
  description: string;
  rows: StatusRow[];
}) {
  const max = Math.max(...rows.map((row) => row.count), 1);
  return (
    <Card className="gap-4 p-5 shadow-xs">
      <CardHeader className="gap-1 p-0">
        <CardTitle className="font-normal text-sm">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <ul className="flex flex-col gap-2.5">
        {rows.map((row) => {
          const ratio = row.count / max;
          return (
            <li key={row.key} className="flex flex-col gap-1">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="truncate">{row.label}</span>
                <span className="flex shrink-0 items-baseline gap-2 tabular-nums">
                  <span className="font-medium">{integer(row.count)}</span>
                  <span className="w-20 text-end text-muted-foreground text-xs">{compactMoney(row.amount)}</span>
                </span>
              </div>
              <span className="h-1.5 overflow-hidden rounded-full bg-muted">
                <span
                  className="block h-full rounded-full bg-foreground"
                  style={{ width: `${ratio * 100}%`, opacity: 0.2 + ratio * 0.65 }}
                />
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
