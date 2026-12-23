"use client";

import { useMemo } from "react";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Bar, BarChart, CartesianGrid, Cell, XAxis, YAxis } from "recharts";

import { ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatTick, formatValue } from "../../domain/chart-values";
import { numeric, xKey } from "./chart-data";
import { BarValues } from "./chart-labels";
import { BAR_END, CARTESIAN_MARGIN, categoryTicks, histogramBins, labelled } from "./chart-layout";
import { ChartEmpty } from "./chart-svg";

/* Столбцы особого смысла: гистограмма считает корзины значений, «водопад» складывает изменения уровня. */

export function HistogramPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const data = useMemo(() => histogramBins(spec, locale), [locale, spec]);
  if (data.length === 0) return <ChartEmpty />;
  return (
    <BarChart data={data} margin={CARTESIAN_MARGIN} width={640} height={208} accessibilityLayer>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="bin" tickLine={false} axisLine={false} {...categoryTicks(data.map((row) => row.bin))} />
      <YAxis tickLine={false} axisLine={false} width={32} allowDecimals={false} />
      <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
      <Bar
        dataKey="count"
        name={spec.series[0]?.label}
        fill="var(--chart-1)"
        radius={BAR_END}
        isAnimationActive={false}
      >
        {labelled(data.length, false) ? <BarValues locale={locale} horizontal={false} /> : null}
      </Bar>
    </BarChart>
  );
}

export function WaterfallPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const data = useMemo(() => {
    const key = spec.series[0]?.key;
    if (!key) return [];
    let level = 0;
    return spec.rows.map((row) => {
      const value = numeric(row[key]) ?? 0;
      const start = level;
      level += value;
      return {
        name: formatCategory(locale, row[xKey(spec)]),
        base: Math.min(start, level),
        delta: Math.abs(value),
        value,
      };
    });
  }, [locale, spec]);
  if (data.length === 0) return <ChartEmpty />;
  return (
    <BarChart data={data} margin={CARTESIAN_MARGIN} width={640} height={208} accessibilityLayer>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="name" tickLine={false} axisLine={false} {...categoryTicks(data.map((row) => row.name))} />
      <YAxis tickLine={false} axisLine={false} width={44} tickFormatter={(value) => formatTick(locale, value)} />
      <ChartTooltip
        content={
          <ChartTooltipContent
            indicator="line"
            formatter={(value, name) => (
              <div className="flex w-full items-center justify-between gap-4">
                <span className="text-muted-foreground">{name}</span>
                <span className="font-medium font-mono text-foreground tabular-nums">
                  {formatValue(locale, typeof value === "number" ? value : null)}
                </span>
              </div>
            )}
          />
        }
      />
      <Bar dataKey="base" stackId="waterfall" fill="transparent" tooltipType="none" isAnimationActive={false} />
      <Bar
        dataKey="delta"
        stackId="waterfall"
        name={spec.series[0]?.label}
        radius={[3, 3, 0, 0]}
        isAnimationActive={false}
      >
        {data.map((row) => (
          <Cell
            key={`${row.name}-${row.value}-${row.delta}`}
            fill={row.value >= 0 ? "var(--chart-1)" : "var(--destructive)"}
          />
        ))}
      </Bar>
    </BarChart>
  );
}
