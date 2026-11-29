"use client";

import { useMemo } from "react";

// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Bar, BarChart, CartesianGrid, Cell, XAxis, YAxis } from "recharts";

import { ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatTick, formatValue } from "../../domain/chart-values";
import { Axes, Legend, ValueTooltip } from "./cartesian-shared";
import { isIntegerRow, numeric, xKey } from "./chart-data";
import { MARGIN } from "./chart-geometry";
import { ChartEmpty } from "./chart-svg";

const BAR_END: [number, number, number, number] = [4, 4, 0, 0];

export function BarPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const horizontal = spec.orientation === "horizontal";
  const stacked = spec.shape === "stacked_bar" || spec.stacked;
  const last = spec.series.length - 1;
  const x = xKey(spec);
  return (
    <BarChart
      data={spec.rows}
      margin={MARGIN}
      width={640}
      height={208}
      layout={horizontal ? "vertical" : "horizontal"}
      accessibilityLayer
    >
      {horizontal ? (
        <>
          <CartesianGrid horizontal={false} />
          <XAxis type="number" tickFormatter={(value) => formatTick(locale, value)} />
          <YAxis
            type="category"
            dataKey={x}
            width={90}
            tickLine={false}
            axisLine={false}
            tickFormatter={(value) => formatCategory(locale, value)}
          />
        </>
      ) : (
        <Axes spec={spec} locale={locale} integers={spec.rows.every(isIntegerRow(spec))} />
      )}
      <ValueTooltip locale={locale} />
      <Legend count={spec.series.length} />
      {spec.series.map((item, index) => (
        <Bar
          key={item.key}
          dataKey={item.key}
          name={item.label}
          stackId={stacked ? "stack" : undefined}
          fill={`var(--color-${item.key})`}
          stroke={stacked ? "var(--background)" : undefined}
          strokeWidth={stacked ? 2 : 0}
          radius={!stacked || index === last ? BAR_END : 0}
          isAnimationActive={false}
        />
      ))}
    </BarChart>
  );
}

export function HistogramPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const data = useMemo(() => {
    const key = spec.series[0]?.key;
    if (!key) return [];
    const values = spec.rows.map((row) => numeric(row[key])).filter((value): value is number => value !== null);
    if (values.length === 0) return [];
    const bins = Math.max(spec.bins ?? 12, 2);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const width = (max - min) / bins || 1;
    const counts = Array.from({ length: bins }, (_, index) => ({
      bin: `${formatCategory(locale, min + index * width)}–${formatCategory(locale, min + (index + 1) * width)}`,
      count: 0,
    }));
    for (const value of values) {
      const index = Math.min(bins - 1, Math.max(0, Math.floor((value - min) / width)));
      const bin = counts[index];
      if (bin) bin.count += 1;
    }
    return counts;
  }, [locale, spec.bins, spec.rows, spec.series]);
  if (data.length === 0) return <ChartEmpty />;
  return (
    <BarChart data={data} margin={MARGIN} width={640} height={208} accessibilityLayer>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="bin" tickLine={false} axisLine={false} minTickGap={18} />
      <YAxis tickLine={false} axisLine={false} width={32} allowDecimals={false} />
      <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
      <Bar
        dataKey="count"
        name={spec.series[0]?.label}
        fill="var(--chart-1)"
        radius={BAR_END}
        isAnimationActive={false}
      />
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
    <BarChart data={data} margin={MARGIN} width={640} height={208} accessibilityLayer>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="name" tickLine={false} axisLine={false} minTickGap={20} />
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
