"use client";

import { Card } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";
import { RechartsProvider, useRecharts } from "@/features/products/ui/recharts-provider";
import { shortDate } from "@/features/store-portal/domain/format";

import type { DashboardPoint } from "../model/ecosystem-types";

const ORDERS: ChartConfig = {
  orders: { label: "Заказы", color: "var(--chart-1)" },
  gmv: { label: "GMV", color: "var(--chart-2)" },
};
const SALES: ChartConfig = {
  revenue: { label: "Выручка", color: "var(--chart-2)" },
  profit: { label: "Прибыль", color: "var(--chart-3)" },
};
const LEO: ChartConfig = { cost: { label: "Leo, $", color: "var(--chart-4)" } };

const compact = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const moneyTick = (value: number) => compact.format(value);
const usdTick = (value: number) => `$${value.toFixed(2)}`;

/** Daily order, store-sale and Leo curves; recharts loads in its own chunk. */
export function DashboardCharts({ points }: { points: DashboardPoint[] }) {
  if (points.length < 2) return null;
  const rows = points.map((point) => ({ ...point, label: shortDate(point.day) }));
  return (
    <RechartsProvider>
      <Charts rows={rows} />
    </RechartsProvider>
  );
}

function Charts({ rows }: { rows: (DashboardPoint & { label: string })[] }) {
  const { Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Line, XAxis, YAxis } = useRecharts();
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card className="gap-3 p-5">
        <div>
          <h2 className="font-semibold text-base">Заказы и GMV</h2>
          <p className="text-muted-foreground text-xs">Неотменённые заказы и их сумма по дням</p>
        </div>
        <ChartContainer config={ORDERS} className="aspect-auto h-64 w-full">
          <ComposedChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis yAxisId="orders" tickLine={false} axisLine={false} width={36} allowDecimals={false} />
            <YAxis
              yAxisId="money"
              orientation="right"
              tickLine={false}
              axisLine={false}
              width={64}
              tickFormatter={moneyTick}
            />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Bar yAxisId="orders" dataKey="orders" fill="var(--color-orders)" radius={[4, 4, 0, 0]} />
            <Line yAxisId="money" dataKey="gmv" type="monotone" stroke="var(--color-gmv)" strokeWidth={2} dot={false} />
          </ComposedChart>
        </ChartContainer>
      </Card>

      <Card className="gap-3 p-5">
        <div>
          <h2 className="font-semibold text-base">Продажи магазинов</h2>
          <p className="text-muted-foreground text-xs">Выручка и прибыль по дням</p>
        </div>
        <ChartContainer config={SALES} className="aspect-auto h-64 w-full">
          <AreaChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="dashboard-revenue" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--color-revenue)" stopOpacity={0.3} />
                <stop offset="100%" stopColor="var(--color-revenue)" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis tickLine={false} axisLine={false} width={64} tickFormatter={moneyTick} />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Area
              dataKey="revenue"
              type="monotone"
              stroke="var(--color-revenue)"
              strokeWidth={2}
              fill="url(#dashboard-revenue)"
            />
            <Line dataKey="profit" type="monotone" stroke="var(--color-profit)" strokeWidth={2} dot={false} />
          </AreaChart>
        </ChartContainer>
      </Card>

      <Card className="gap-3 p-5 xl:col-span-2">
        <div>
          <h2 className="font-semibold text-base">Расход Leo по дням</h2>
          <p className="text-muted-foreground text-xs">Стоимость запросов Leo в долларах</p>
        </div>
        <ChartContainer config={LEO} className="aspect-auto h-52 w-full">
          <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={usdTick} />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Bar dataKey="leoCostUsd" fill="var(--color-cost)" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ChartContainer>
      </Card>
    </div>
  );
}
