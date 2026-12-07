import { useEffect, useState } from "react";

import { Card } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { SupplierDashboard } from "../model/supplier-dashboard";

const CONFIG = {
  value: { label: "Продажи" },
} satisfies ChartConfig;

const COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
  "var(--chart-6)",
];
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

const compactRub = (value: number) => `₽${COMPACT.format(value)}`;
const loadCharts = () => import("recharts");

function BrandPie({ data }: { data: SupplierDashboard["topBrands"] }) {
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

  const top = data.slice(0, 5);
  const rest = data.slice(5).reduce((sum, row) => sum + row.amount, 0);
  const rows = rest > 0 ? [...top, { key: "other", label: "Другие", amount: rest }] : top;
  const total = rows.reduce((sum, row) => sum + row.amount, 0);

  if (rows.length === 0) {
    return <p className="text-muted-foreground text-sm">Продаж по брендам пока нет.</p>;
  }

  if (!charts) {
    return <div className="h-52 w-full animate-pulse rounded-lg bg-muted/30" aria-hidden="true" />;
  }
  const { Cell, Pie, PieChart } = charts;

  return (
    <div className="flex min-h-52 flex-col items-center gap-2">
      <ChartContainer config={CONFIG} className="mx-auto aspect-square h-44">
        <PieChart>
          <ChartTooltip
            content={
              <ChartTooltipContent
                formatter={(value, _name, item) => (
                  <div className="flex w-full items-center justify-between gap-4">
                    <span className="text-muted-foreground">{item.payload.label}</span>
                    <span className="font-medium tabular-nums">{compactRub(Number(value))}</span>
                  </div>
                )}
              />
            }
          />
          <Pie data={rows} dataKey="amount" nameKey="label" innerRadius={0} paddingAngle={2} strokeWidth={0}>
            {rows.map((row, index) => (
              <Cell key={row.key} fill={COLORS[index % COLORS.length]} />
            ))}
          </Pie>
        </PieChart>
      </ChartContainer>
      <ul className="flex w-full flex-col gap-1">
        {rows.map((row, index) => (
          <li key={row.key} className="flex items-center gap-2 text-xs">
            <span
              className="size-2 shrink-0 rounded-full"
              style={{ backgroundColor: COLORS[index % COLORS.length] }}
              aria-hidden="true"
            />
            <span className="min-w-0 flex-1 truncate">{row.label}</span>
            <span className="shrink-0 text-muted-foreground tabular-nums">
              {total > 0 ? `${Math.round((row.amount / total) * 100)}%` : "0%"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Products({ rows }: { rows: SupplierDashboard["topProducts"] }) {
  if (rows.length === 0) return <p className="text-muted-foreground text-sm">Проданных товаров пока нет.</p>;
  return (
    <ol className="flex flex-col divide-y">
      {rows.slice(0, 10).map((row, index) => (
        <li key={row.key} className="flex items-center gap-3 py-2 text-sm">
          <span className="w-4 shrink-0 text-muted-foreground text-xs tabular-nums">{index + 1}</span>
          <span className="min-w-0 flex-1 truncate">{row.label}</span>
          <span className="shrink-0 text-muted-foreground text-xs tabular-nums">
            {INTEGER.format(row.quantity)} шт.
          </span>
          <span className="w-20 shrink-0 text-end font-medium text-xs tabular-nums">{compactRub(row.amount)}</span>
        </li>
      ))}
    </ol>
  );
}

function Stores({ rows }: { rows: SupplierDashboard["topStores"] }) {
  if (rows.length === 0) return <p className="text-muted-foreground text-sm">Заказов магазинов пока нет.</p>;
  return (
    <ol className="flex flex-col divide-y">
      {rows.slice(0, 10).map((row, index) => (
        <li key={row.key} className="flex items-center gap-3 py-2 text-sm">
          <span className="w-4 shrink-0 text-muted-foreground text-xs tabular-nums">{index + 1}</span>
          <span className="min-w-0 flex-1 truncate">{row.label}</span>
          <span className="shrink-0 text-muted-foreground text-xs tabular-nums">{INTEGER.format(row.orders)} зак.</span>
          <span className="w-20 shrink-0 text-end font-medium text-xs tabular-nums">{compactRub(row.amount)}</span>
        </li>
      ))}
    </ol>
  );
}

/** The three lists under the KPI cards: products, brand mix and buying stores. */
export function DashboardBreakdowns({ data }: { data: SupplierDashboard }) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="gap-3 p-5 shadow-xs">
        <h2 className="font-medium text-sm">Топ-10 продаваемых товаров</h2>
        <Products rows={data.topProducts} />
      </Card>
      <Card className="gap-3 p-5 shadow-xs">
        <h2 className="font-medium text-sm">Структура продаж по брендам</h2>
        <BrandPie data={data.topBrands} />
      </Card>
      <Card className="gap-3 p-5 shadow-xs">
        <h2 className="font-medium text-sm">Топ магазинов по объёму закупок</h2>
        <Stores rows={data.topStores} />
      </Card>
    </div>
  );
}
