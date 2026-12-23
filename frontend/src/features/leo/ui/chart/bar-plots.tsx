"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatTick } from "../../domain/chart-values";
import { Axes, Legend, ValueTooltip } from "./cartesian-shared";
import { isIntegerRow, xKey } from "./chart-data";
import { BarValues } from "./chart-labels";
import { BAR_END, BAR_SIDE, CARTESIAN_MARGIN, categoryAxisWidth, labelled } from "./chart-layout";

export function BarPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const horizontal = spec.orientation === "horizontal";
  const stacked = spec.shape === "stacked_bar" || spec.stacked;
  const last = spec.series.length - 1;
  const x = xKey(spec);
  const labels = spec.rows.map((row) => formatCategory(locale, row[x]));
  const values = labelled(spec.rows.length * spec.series.length, stacked);
  const end = horizontal ? BAR_SIDE : BAR_END;
  return (
    <BarChart
      data={spec.rows}
      margin={CARTESIAN_MARGIN}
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
            width={categoryAxisWidth(labels)}
            interval={0}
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
          radius={!stacked || index === last ? end : 0}
          isAnimationActive={false}
        >
          {values ? <BarValues locale={locale} horizontal={horizontal} /> : null}
        </Bar>
      ))}
    </BarChart>
  );
}
