"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { CartesianGrid, Scatter, ScatterChart, XAxis, YAxis, ZAxis } from "recharts";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatTick } from "../../domain/chart-values";
import { Legend, ValueTooltip } from "./cartesian-shared";
import { numeric, xKey } from "./chart-data";
import { CARTESIAN_MARGIN } from "./chart-layout";

export function ScatterPlot({ spec, locale, bubble }: { spec: ChartSpec; locale: string; bubble: boolean }) {
  const x = xKey(spec);
  const numericX = spec.rows.every((row) => numeric(row[x]) !== null);
  return (
    <ScatterChart margin={CARTESIAN_MARGIN} width={640} height={208} accessibilityLayer>
      <CartesianGrid />
      <XAxis
        dataKey={x}
        type={numericX ? "number" : "category"}
        tickLine={false}
        axisLine={false}
        tickMargin={8}
        tickFormatter={(value) => formatCategory(locale, value)}
      />
      <YAxis
        type="number"
        width={44}
        tickLine={false}
        axisLine={false}
        tickFormatter={(value) => formatTick(locale, value)}
      />
      {bubble ? <ZAxis dataKey={spec.size ?? "size"} range={[60, 320]} /> : null}
      <ValueTooltip locale={locale} />
      <Legend count={spec.series.length} />
      {spec.series.map((item) => (
        <Scatter
          key={item.key}
          data={spec.rows}
          dataKey={item.key}
          name={item.label}
          fill={`var(--color-${item.key})`}
          isAnimationActive={false}
        />
      ))}
    </ScatterChart>
  );
}
