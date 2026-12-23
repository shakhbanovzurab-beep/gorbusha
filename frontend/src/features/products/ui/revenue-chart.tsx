import { useEffect, useState } from "react";

import { cn } from "cn";

import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import { money } from "../model/format";
import type { RevenuePoint } from "../model/revenue";

const CONFIG = {
  revenue: { label: "Выручка", color: "var(--chart-2)" },
} satisfies ChartConfig;

const AXIS = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const axisTick = (value: number) => AXIS.format(value);

const loadCharts = () => import("recharts");

/** Revenue over the chosen window: hours, days or months, with a tooltip in rubles. */
export function RevenueChart({ points, className }: { points: RevenuePoint[]; className?: string }) {
  const [charts, setCharts] = useState<typeof import("recharts") | null>(null);

  // recharts грузится отдельным чанком: график не входит в основной бандл страницы.
  useEffect(() => {
    let alive = true;
    void loadCharts()
      .then((module) => {
        if (alive) setCharts(module);
      })
      .catch(() => {
        // Без recharts остаётся заглушка: страница продолжает работать.
      });
    return () => {
      alive = false;
    };
  }, []);

  if (!charts) {
    return <div className={cn("h-64 w-full animate-pulse rounded-lg bg-muted/30", className)} aria-hidden="true" />;
  }

  const { Area, AreaChart, CartesianGrid, XAxis, YAxis } = charts;

  return (
    <ChartContainer config={CONFIG} className={cn("aspect-auto w-full", className)} aria-hidden="true">
      <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 12, left: 0 }}>
        <defs>
          <linearGradient id="revenue-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-revenue)" stopOpacity={0.28} />
            <stop offset="100%" stopColor="var(--color-revenue)" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis
          dataKey="label"
          height={32}
          interval="preserveStartEnd"
          tickLine={false}
          axisLine={false}
          tickMargin={10}
          minTickGap={20}
        />
        <YAxis tickLine={false} axisLine={false} width={64} tickFormatter={axisTick} />
        <ChartTooltip
          cursor={{ stroke: "var(--border)" }}
          content={
            <ChartTooltipContent
              formatter={(value) => (
                <div className="flex w-full items-center justify-between gap-4">
                  <span className="text-muted-foreground">Выручка</span>
                  <span className="font-medium tabular-nums">{money(Number(value))}</span>
                </div>
              )}
            />
          }
        />
        <Area
          dataKey="amount"
          type="monotone"
          stroke="var(--color-revenue)"
          strokeWidth={2}
          fill="url(#revenue-fill)"
          activeDot={{ r: 4 }}
        />
      </AreaChart>
    </ChartContainer>
  );
}
