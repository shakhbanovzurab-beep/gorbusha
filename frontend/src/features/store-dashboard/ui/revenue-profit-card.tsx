import { type ReactNode, useEffect, useState } from "react";

import { Card } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { DashboardReport } from "../model/report";

const CONFIG = {
  revenue: { label: "Выручка", color: "#4f8cff" },
  profit: { label: "Прибыль", color: "#34c759" },
} satisfies ChartConfig;

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const compactRub = (value: number) => `${COMPACT.format(value)} ₽`;
const loadCharts = () => import("recharts");

/** Revenue and profit over the chosen window; the period and widgets live in the header. */
export function StoreRevenueProfitCard({ report, controls }: { report: DashboardReport; controls: ReactNode }) {
  const [charts, setCharts] = useState<typeof import("recharts") | null>(null);

  useEffect(() => {
    let alive = true;
    void loadCharts()
      .then((module) => {
        if (alive) setCharts(module);
      })
      .catch(() => {
        // Without recharts the card keeps its empty state.
      });
    return () => {
      alive = false;
    };
  }, []);

  const points = report.revenuePoints.map((point, index) => ({
    label: point.label,
    revenue: point.amount,
    profit: report.profitPoints[index]?.amount ?? 0,
  }));

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="font-medium text-sm">Динамика выручки и прибыли</h2>
          <div className="flex flex-wrap gap-3 text-muted-foreground text-xs">
            <span className="flex items-center gap-1.5">
              <span className="size-2 rounded-full bg-[#4f8cff]" aria-hidden="true" />
              Выручка
            </span>
            <span className="flex items-center gap-1.5">
              <span className="size-2 rounded-full bg-[#34c759]" aria-hidden="true" />
              Прибыль
            </span>
          </div>
        </div>
        {controls}
      </div>

      {charts ? (
        <ChartContainer config={CONFIG} className="h-80 w-full" aria-hidden="true">
          <charts.ComposedChart data={points} margin={{ top: 8, right: 8, bottom: 12, left: 0 }}>
            <defs>
              <linearGradient id="store-revenue-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--color-revenue)" stopOpacity={0.25} />
                <stop offset="100%" stopColor="var(--color-revenue)" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <charts.CartesianGrid vertical={false} strokeDasharray="3 3" />
            <charts.XAxis
              dataKey="label"
              height={32}
              interval="preserveStartEnd"
              tickLine={false}
              axisLine={false}
              tickMargin={10}
              minTickGap={20}
            />
            <charts.YAxis
              tickLine={false}
              axisLine={false}
              width={64}
              tickFormatter={(value: number) => COMPACT.format(value)}
            />
            <ChartTooltip
              cursor={{ stroke: "var(--border)" }}
              content={
                <ChartTooltipContent
                  formatter={(value, name) => (
                    <div className="flex w-full items-center justify-between gap-4">
                      <span className="text-muted-foreground">{name === "profit" ? "Прибыль" : "Выручка"}</span>
                      <span className="font-medium tabular-nums">{compactRub(Number(value))}</span>
                    </div>
                  )}
                />
              }
            />
            <charts.Area
              dataKey="revenue"
              type="monotone"
              stroke="var(--color-revenue)"
              strokeWidth={2}
              fill="url(#store-revenue-fill)"
              activeDot={{ r: 4 }}
            />
            <charts.Line
              dataKey="profit"
              type="monotone"
              stroke="var(--color-profit)"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
            />
          </charts.ComposedChart>
        </ChartContainer>
      ) : (
        <div className="h-80 w-full animate-pulse rounded-lg bg-muted/30" aria-hidden="true" />
      )}
    </Card>
  );
}
