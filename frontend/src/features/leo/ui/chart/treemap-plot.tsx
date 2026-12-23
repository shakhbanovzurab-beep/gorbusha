"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Treemap, type TreemapNode } from "recharts";
import { useLocale } from "use-intl";

import { ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatValue } from "../../domain/chart-values";
import { chartColor } from "./chart-colors";
import { numeric, xKey } from "./chart-data";
import { ChartEmpty } from "./chart-svg";

function TreemapCell({ x, y, width, height, name, value, index, depth }: TreemapNode) {
  const locale = useLocale();
  if (depth !== 1) return <g />;
  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        rx={4}
        fill={chartColor(index)}
        stroke="var(--background)"
        strokeWidth={2}
      />
      {width > 54 && height > 24 ? (
        <text x={x + 8} y={y + 18} fill="var(--background)" fontSize={10}>
          {String(name).slice(0, Math.max(Math.floor(width / 7), 1))}
        </text>
      ) : null}
      {width > 54 && height > 38 ? (
        <text x={x + 8} y={y + 32} fill="var(--background)" fontSize={9} opacity={0.8}>
          {formatValue(locale, typeof value === "number" ? value : null)}
        </text>
      ) : null}
    </g>
  );
}

export function TreemapPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const value = spec.series[0]?.key;
  const data = value
    ? spec.rows
        .map((row) => ({
          name: formatCategory(locale, row[xKey(spec)]),
          value: numeric(row[value]) ?? 0,
        }))
        .filter((row) => row.value > 0)
    : [];
  if (data.length === 0) return <ChartEmpty />;
  return (
    <ChartContainer
      config={{ value: { label: spec.series[0]?.label ?? "" } }}
      className="aspect-auto h-52 w-full"
      role="img"
      aria-label={label}
    >
      <Treemap
        width={640}
        height={208}
        data={data}
        dataKey="value"
        nameKey="name"
        aspectRatio={4 / 3}
        content={TreemapCell}
        isAnimationActive={false}
      >
        <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
      </Treemap>
    </ChartContainer>
  );
}
