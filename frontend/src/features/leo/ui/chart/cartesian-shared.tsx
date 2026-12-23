"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { CartesianGrid, XAxis, YAxis } from "recharts";

import { ChartLegend, ChartTooltip } from "@/components/ui/chart";
import { ChartLegendContent } from "@/components/ui/chart-legend";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatTick, formatValue } from "../../domain/chart-values";
import { xKey } from "./chart-data";
import { categoryTicks } from "./chart-layout";

export function Axes({ spec, locale, integers }: { spec: ChartSpec; locale: string; integers: boolean }) {
  const x = xKey(spec);
  const labels = spec.rows.map((row) => formatCategory(locale, row[x]));
  return (
    <>
      <CartesianGrid vertical={false} />
      <XAxis
        dataKey={x}
        tickLine={false}
        axisLine={false}
        tickMargin={8}
        {...categoryTicks(labels)}
        tickFormatter={(value) => formatCategory(locale, value)}
      />
      <YAxis
        tickLine={false}
        axisLine={false}
        width={44}
        allowDecimals={!integers}
        tickFormatter={(value) => formatTick(locale, value)}
      />
    </>
  );
}

export function Legend({ count }: { count: number }) {
  return count > 1 ? <ChartLegend itemSorter={null} content={<ChartLegendContent />} /> : null;
}

export function ValueTooltip({ locale }: { locale: string }) {
  return (
    <ChartTooltip
      cursor={{ stroke: "var(--border)" }}
      content={
        <ChartTooltipContent
          indicator="line"
          labelFormatter={(label) => formatCategory(locale, typeof label === "number" ? label : String(label))}
          formatter={(value, name, item) => (
            <div className="flex w-full items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <span className="h-2.5 w-1 rounded-full" style={{ background: item.color }} />
                {name}
              </span>
              <span className="font-medium font-mono text-foreground tabular-nums">
                {formatValue(locale, typeof value === "number" ? value : null)}
              </span>
            </div>
          )}
        />
      }
    />
  );
}
