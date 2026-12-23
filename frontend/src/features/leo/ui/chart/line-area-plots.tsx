"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Area, AreaChart, Line, LineChart } from "recharts";

import type { ChartSpec } from "../../domain/artifacts";
import { Axes, Legend, ValueTooltip } from "./cartesian-shared";
import { isIntegerRow } from "./chart-data";
import { CARTESIAN_MARGIN } from "./chart-layout";

export function LinePlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const marked = spec.rows.length <= 31;
  return (
    <LineChart data={spec.rows} margin={CARTESIAN_MARGIN} width={640} height={208} accessibilityLayer>
      <Axes spec={spec} locale={locale} integers={spec.rows.every(isIntegerRow(spec))} />
      <ValueTooltip locale={locale} />
      <Legend count={spec.series.length} />
      {spec.series.map((item) => (
        <Line
          key={item.key}
          dataKey={item.key}
          name={item.label}
          type="linear"
          stroke={`var(--color-${item.key})`}
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          dot={
            marked
              ? {
                  r: 4,
                  fill: `var(--color-${item.key})`,
                  stroke: "var(--background)",
                  strokeWidth: 2,
                }
              : false
          }
          activeDot={{ r: 4, stroke: "var(--background)", strokeWidth: 2 }}
          isAnimationActive={false}
        />
      ))}
    </LineChart>
  );
}

export function AreaPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  return (
    <AreaChart data={spec.rows} margin={CARTESIAN_MARGIN} width={640} height={208} accessibilityLayer>
      <Axes spec={spec} locale={locale} integers={spec.rows.every(isIntegerRow(spec))} />
      <ValueTooltip locale={locale} />
      <Legend count={spec.series.length} />
      {spec.series.map((item) => (
        <Area
          key={item.key}
          dataKey={item.key}
          name={item.label}
          fill={`var(--color-${item.key})`}
          stroke={`var(--color-${item.key})`}
          fillOpacity={0.22}
          strokeWidth={2}
          stackId={spec.stacked ? "stack" : undefined}
          isAnimationActive={false}
        />
      ))}
    </AreaChart>
  );
}
