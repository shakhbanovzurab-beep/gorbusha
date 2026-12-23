"use client";

import type { ReactNode } from "react";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import {
  Cell,
  Funnel,
  FunnelChart,
  LabelList,
  Pie,
  PieChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
} from "recharts";
import { useLocale } from "use-intl";

import { ChartContainer, ChartLegend, ChartTooltip } from "@/components/ui/chart";
import { ChartLegendContent } from "@/components/ui/chart-legend";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatValue, seriesConfig } from "../../domain/chart-values";
import { chartColor } from "./chart-colors";
import { numeric, xKey } from "./chart-data";
import { ChartEmpty } from "./chart-svg";

function valueContent(locale: string) {
  return (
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
  );
}

function RadarPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const x = xKey(spec);
  return (
    <RadarChart data={spec.rows} width={640} height={208} margin={{ top: 8, right: 28, bottom: 8, left: 28 }}>
      <PolarGrid />
      <PolarAngleAxis dataKey={x} tick={{ fill: "var(--muted-foreground)", fontSize: 9 }} />
      <PolarRadiusAxis tick={{ fill: "var(--muted-foreground)", fontSize: 8 }} />
      <ChartTooltip content={valueContent(locale)} />
      {spec.series.length > 1 ? <ChartLegend itemSorter={null} content={<ChartLegendContent />} /> : null}
      {spec.series.map((item) => (
        <Radar
          key={item.key}
          dataKey={item.key}
          name={item.label}
          stroke={`var(--color-${item.key})`}
          fill={`var(--color-${item.key})`}
          fillOpacity={0.18}
          isAnimationActive={false}
        />
      ))}
    </RadarChart>
  );
}

type Slice = { name: string; value: number };

function slices(spec: ChartSpec, locale: string): Slice[] {
  const key = spec.series[0]?.key;
  if (!key) return [];
  return spec.rows
    .map((row) => ({
      name: formatCategory(locale, row[xKey(spec)]),
      value: numeric(row[key]) ?? 0,
    }))
    .filter((row) => row.value !== 0);
}

type LegendItem = { value?: string | number; color?: string };

function PieLegend({ payload }: { payload?: ReadonlyArray<LegendItem> }) {
  if (!payload?.length) return null;
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 pt-2 text-xs">
      {payload.map((item) => (
        <span key={`${item.value}-${item.color}`} className="flex items-center gap-1.5">
          <span className="size-2 shrink-0 rounded-[2px]" style={{ backgroundColor: item.color }} />
          <span className="text-muted-foreground">{item.value}</span>
        </span>
      ))}
    </div>
  );
}

function PiePlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const rows = slices(spec, locale);
  if (rows.length === 0) return <ChartEmpty />;
  return (
    <PieChart width={640} height={208} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
      <ChartTooltip content={valueContent(locale)} />
      <Pie
        data={rows}
        nameKey="name"
        dataKey="value"
        innerRadius={spec.donut ? 52 : 0}
        outerRadius={82}
        paddingAngle={spec.donut ? 2 : 0}
        isAnimationActive={false}
      >
        {rows.map((row, index) => (
          <Cell key={`${row.name}-${row.value}`} fill={chartColor(index)} />
        ))}
      </Pie>
      <ChartLegend content={<PieLegend />} />
    </PieChart>
  );
}

function FunnelPlot({ spec, locale }: { spec: ChartSpec; locale: string }) {
  const rows = slices(spec, locale).toSorted((left, right) => right.value - left.value);
  if (rows.length === 0) return <ChartEmpty />;
  return (
    <FunnelChart width={640} height={208} margin={{ top: 8, right: 96, bottom: 8, left: 8 }}>
      <ChartTooltip content={valueContent(locale)} />
      <Funnel data={rows} dataKey="value" nameKey="name" isAnimationActive={false}>
        <LabelList position="right" fill="var(--foreground)" stroke="none" dataKey="name" fontSize={10} />
        {rows.map((row, index) => (
          <Cell key={`${row.name}-${row.value}`} fill={chartColor(index)} />
        ))}
      </Funnel>
    </FunnelChart>
  );
}

/** Recharts radial charts; the pie and funnel take their colours from the theme's chart set. */
export function RadialPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  let chart: ReactNode;
  if (spec.shape === "radar") chart = <RadarPlot spec={spec} locale={locale} />;
  else if (spec.shape === "pie") chart = <PiePlot spec={spec} locale={locale} />;
  else if (spec.shape === "funnel") chart = <FunnelPlot spec={spec} locale={locale} />;
  else chart = <ChartEmpty />;
  return (
    <ChartContainer
      config={seriesConfig(spec.series)}
      className="aspect-auto h-52 w-full"
      role="img"
      aria-label={label}
    >
      {chart}
    </ChartContainer>
  );
}
