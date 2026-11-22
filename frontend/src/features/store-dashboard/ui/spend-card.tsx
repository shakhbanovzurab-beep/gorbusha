import { useEffect, useState } from "react";

import { cn } from "cn";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { Card } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";
import { money } from "@/features/store-portal/domain/format";

import type { DashboardReport } from "../model/report";

const CONFIG = {
  spend: { label: "Закупки", color: "var(--chart-2)" },
} satisfies ChartConfig;

const AXIS = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const axisTick = (value: number) => AXIS.format(value);

const loadCharts = () => import("recharts");

/** The shop's purchasing volume over twelve months: the dashboard's main number. */
export function SpendCard({ report }: { report: DashboardReport }) {
  const positive = report.spendDelta >= 0;
  const [charts, setCharts] = useState<typeof import("recharts") | null>(null);

  // recharts грузится отдельным чанком: график не входит в основной бандл страницы.
  useEffect(() => {
    let alive = true;
    void loadCharts()
      .then((module) => {
        if (alive) setCharts(module);
      })
      .catch(() => {
        // Без recharts остаётся заглушка: карточка продолжает работать.
      });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="text-muted-foreground text-sm">Закупки за 12 месяцев</span>
          <span className="font-semibold text-3xl tabular-nums tracking-tight">{money(report.spend)}</span>
          <span className="flex items-center gap-1 text-xs">
            <span
              className={cn(
                "flex items-center gap-0.5 font-medium",
                positive ? "text-emerald-700 dark:text-emerald-400" : "text-destructive",
              )}
            >
              {positive ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
              {positive ? "+" : ""}
              {report.spendDelta.toFixed(1)}%
            </span>
            <span className="text-muted-foreground">к прошлому году · {money(report.previousSpend)}</span>
          </span>
        </div>
        <p className="max-w-56 text-end text-muted-foreground text-xs">
          Все закупки у поставщиков платформы, без отменённых заказов.
        </p>
      </div>

      {charts ? (
        <ChartContainer config={CONFIG} className="aspect-auto h-64 w-full" aria-hidden="true">
          <charts.AreaChart data={report.points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="store-spend-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--color-spend)" stopOpacity={0.28} />
                <stop offset="100%" stopColor="var(--color-spend)" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <charts.CartesianGrid vertical={false} strokeDasharray="3 3" />
            <charts.XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={20} />
            <charts.YAxis tickLine={false} axisLine={false} width={64} tickFormatter={axisTick} />
            <ChartTooltip
              cursor={{ stroke: "var(--border)" }}
              content={
                <ChartTooltipContent
                  formatter={(value) => (
                    <div className="flex w-full items-center justify-between gap-4">
                      <span className="text-muted-foreground">Закупки</span>
                      <span className="font-medium tabular-nums">{money(Number(value))}</span>
                    </div>
                  )}
                />
              }
            />
            <charts.Area
              dataKey="amount"
              type="monotone"
              stroke="var(--color-spend)"
              strokeWidth={2}
              fill="url(#store-spend-fill)"
              activeDot={{ r: 4 }}
            />
          </charts.AreaChart>
        </ChartContainer>
      ) : (
        <div className="h-64 w-full animate-pulse rounded-lg bg-muted/30" aria-hidden="true" />
      )}
    </Card>
  );
}
