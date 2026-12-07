import type { ReactNode } from "react";

import { cn } from "cn";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { Card } from "@/components/ui/card";

import type { RevenuePeriod, RevenueReport } from "../model/revenue";
import { money } from "./format";
import { RevenueChart } from "./revenue-chart";

const PERIOD_LABELS: Record<RevenuePeriod, string> = {
  day: "за день",
  week: "за неделю",
  month: "за месяц",
  year: "за год",
  all: "за всё время",
};

/** The revenue KPI and its chart; the period and filters live in the dashboard toolbar. */
export function RevenueCard({
  period,
  report,
  controls,
  className,
}: {
  period: RevenuePeriod;
  report: RevenueReport;
  controls: ReactNode;
  className?: string;
}) {
  const positive = (report.delta ?? 0) >= 0;
  return (
    <Card className={cn("flex flex-col gap-4 p-5 shadow-xs", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="text-muted-foreground text-sm">Выручка {PERIOD_LABELS[period]}</span>
          <span className="font-semibold text-3xl tracking-tight tabular-nums">{money(report.total)}</span>
          <span className="flex items-center gap-1 text-xs">
            {report.delta === null ? (
              <span className="text-muted-foreground">Нет данных за прошлый период</span>
            ) : (
              <>
                <span
                  className={cn(
                    "flex items-center gap-0.5 font-medium",
                    positive ? "text-emerald-700 dark:text-emerald-400" : "text-destructive",
                  )}
                >
                  {positive ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
                  {positive ? "+" : ""}
                  {report.delta.toFixed(1)}%
                </span>
                <span className="text-muted-foreground">к прошлому периоду · {money(report.previous)}</span>
              </>
            )}
          </span>
        </div>
        {controls}
      </div>
      <RevenueChart points={report.points} className="min-h-56 lg:flex-1" />
    </Card>
  );
}
