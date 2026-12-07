import { useEffect, useState } from "react";

import { Card } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";
import { Link } from "@/lib/navigation";

import type { DashboardReport } from "../model/report";
import type { StoreWidgets } from "../model/widgets";

type Charts = typeof import("recharts");
const loadCharts = () => import("recharts");
const COLORS = ["#4f8cff", "#34c759", "#ffb020", "#ff5a6e", "#a26bff", "#2ec7d6"];
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const compactRub = (value: number) => `${COMPACT.format(value)} ₽`;
const PIE = { value: { label: "Продажи" } } satisfies ChartConfig;
const BAR = { amount: { label: "Закупки", color: "#4f8cff" } } satisfies ChartConfig;

function TopProducts({ rows }: { rows: DashboardReport["topProducts"] }) {
  if (rows.length === 0) return <p className="text-muted-foreground text-sm">Проданных товаров пока нет.</p>;
  return (
    <ol className="flex flex-col divide-y">
      {rows.slice(0, 10).map((row, index) => (
        <li key={row.key} className="flex items-center gap-3 py-2 text-sm">
          <span className="w-4 shrink-0 text-muted-foreground text-xs tabular-nums">{index + 1}</span>
          <span className="min-w-0 flex-1 truncate">{row.name}</span>
          <span className="shrink-0 text-muted-foreground text-xs tabular-nums">
            {INTEGER.format(row.quantity)} шт.
          </span>
          <span className="w-20 shrink-0 text-end font-medium text-xs tabular-nums">{compactRub(row.amount)}</span>
        </li>
      ))}
    </ol>
  );
}

function BrandPie({ rows, charts }: { rows: DashboardReport["topBrands"]; charts: Charts }) {
  const top = rows.slice(0, 5);
  const rest = rows.slice(5).reduce((sum, row) => sum + row.amount, 0);
  const data = rest > 0 ? [...top, { key: "other", amount: rest }] : top;
  const total = data.reduce((sum, row) => sum + row.amount, 0);
  if (data.length === 0) return <p className="text-muted-foreground text-sm">Продаж по брендам пока нет.</p>;
  const { Cell, Pie, PieChart } = charts;
  return (
    <div className="flex min-h-52 flex-col items-center gap-2">
      <ChartContainer config={PIE} className="mx-auto aspect-square h-52">
        <PieChart>
          <ChartTooltip
            content={
              <ChartTooltipContent
                formatter={(value) => <span className="font-medium tabular-nums">{compactRub(Number(value))}</span>}
              />
            }
          />
          <Pie data={data} dataKey="amount" nameKey="key" innerRadius={0} paddingAngle={2} strokeWidth={0}>
            {data.map((row, index) => (
              <Cell key={row.key} fill={COLORS[index % COLORS.length]} />
            ))}
          </Pie>
        </PieChart>
      </ChartContainer>
      <ul className="flex w-full flex-col gap-1">
        {data.map((row, index) => (
          <li key={row.key} className="flex items-center gap-2 text-xs">
            <span
              className="size-2 shrink-0 rounded-full"
              style={{ backgroundColor: COLORS[index % COLORS.length] }}
              aria-hidden="true"
            />
            <span className="min-w-0 flex-1 truncate">{row.key === "other" ? "Другие" : row.key}</span>
            <span className="shrink-0 text-muted-foreground tabular-nums">
              {total > 0 ? `${Math.round((row.amount / total) * 100)}%` : "0%"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function SupplierBars({ rows, charts }: { rows: DashboardReport["topSuppliers"]; charts: Charts }) {
  if (rows.length === 0) return <p className="text-muted-foreground text-sm">Закупок у поставщиков пока нет.</p>;
  const data = rows.slice(0, 6);
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = charts;
  return (
    <ChartContainer config={BAR} className="h-64 w-full" aria-hidden="true">
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis
          type="number"
          tickLine={false}
          axisLine={false}
          tickFormatter={(value: number) => COMPACT.format(value)}
        />
        <YAxis dataKey="name" type="category" width={110} tickLine={false} axisLine={false} />
        <ChartTooltip
          cursor={{ fill: "var(--muted)" }}
          content={
            <ChartTooltipContent
              formatter={(value, _name, item) => (
                <div className="flex w-full items-center justify-between gap-4">
                  <span className="text-muted-foreground">{item.payload.name}</span>
                  <span className="font-medium tabular-nums">{compactRub(Number(value))}</span>
                </div>
              )}
            />
          }
        />
        <Bar dataKey="amount" fill="#4f8cff" radius={[0, 4, 4, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

/** The three lists under the KPI cards: products, brand mix and supplier purchases. */
export function StoreDashboardBreakdowns({ report, widgets }: { report: DashboardReport; widgets: StoreWidgets }) {
  const [charts, setCharts] = useState<Charts | null>(null);

  useEffect(() => {
    let alive = true;
    void loadCharts()
      .then((module) => {
        if (alive) setCharts(module);
      })
      .catch(() => {
        // Without recharts the cards keep their empty states.
      });
    return () => {
      alive = false;
    };
  }, []);

  const shown = [widgets.products, widgets.brands, widgets.suppliers];
  if (!shown.some(Boolean)) return null;

  return (
    <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(18rem,1fr))]">
      {widgets.products ? (
        <Card className="gap-3 p-5 shadow-xs">
          <h2 className="font-medium text-sm">Топ-10 продаваемых товаров</h2>
          <TopProducts rows={report.topProducts} />
        </Card>
      ) : null}
      {widgets.brands ? (
        <Card className="gap-3 p-5 shadow-xs">
          <h2 className="font-medium text-sm">Структура продаж по брендам</h2>
          {charts ? (
            <BrandPie rows={report.topBrands} charts={charts} />
          ) : (
            <div className="h-52 animate-pulse rounded-lg bg-muted/30" />
          )}
        </Card>
      ) : null}
      {widgets.suppliers ? (
        <Card className="gap-3 p-5 shadow-xs">
          <h2 className="font-medium text-sm">Динамика закупок у поставщиков</h2>
          {charts ? (
            <SupplierBars rows={report.topSuppliers} charts={charts} />
          ) : (
            <div className="h-64 animate-pulse rounded-lg bg-muted/30" />
          )}
        </Card>
      ) : null}
    </div>
  );
}
