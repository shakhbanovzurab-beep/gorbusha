// biome-ignore-all lint/a11y/noStaticElementInteractions: an SVG hover is a pointer aid; the table shows the same values in text.
"use client";

import { useLocale } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatValue } from "../../domain/chart-values";
import { clipped, field, labelOf, numeric, pairs, pearson, xKey } from "./chart-data";
import { ChartEmpty, ChartSvg, useChartTooltip } from "./chart-svg";

type Matrix = {
  x: string[];
  y: string[];
  value: (xi: number, yi: number) => number | null;
};

function matrixOf(spec: ChartSpec): Matrix {
  const xRole = field(spec, "x", xKey(spec));
  const yRole = field(spec, "y");
  const valueRole = field(spec, "value");
  const longForm = spec.fields?.value !== undefined && spec.fields?.y !== undefined;
  if (longForm) {
    const xs = [...new Set(spec.rows.map((row) => labelOf(row[xRole])))];
    const ys = [...new Set(spec.rows.map((row) => labelOf(row[yRole])))];
    const cells = new Map(
      spec.rows.map((row) => [`${labelOf(row[xRole])}\u0000${labelOf(row[yRole])}`, numeric(row[valueRole])]),
    );
    return { x: xs, y: ys, value: (xi, yi) => cells.get(`${xs[xi]}\u0000${ys[yi]}`) ?? null };
  }
  const x = xKey(spec);
  const xs = spec.rows.map((row) => labelOf(row[x]));
  return {
    x: xs,
    y: spec.series.map((item) => item.label),
    value: (xi, yi) => numeric(spec.rows[xi]?.[spec.series[yi]?.key ?? ""]),
  };
}

function correlationOf(spec: ChartSpec): Matrix | null {
  if (spec.series.length < 2) return null;
  return {
    x: spec.series.map((item) => item.label),
    y: spec.series.map((item) => item.label),
    value: (xi, yi) => {
      const left = spec.series[xi]?.key;
      const right = spec.series[yi]?.key;
      if (!left || !right) return null;
      if (left === right) return 1;
      const paired = pairs(spec.rows, left, right);
      return pearson(paired.left, paired.right);
    },
  };
}

function shade(value: number | null, min: number, max: number, correlation: boolean): string {
  if (value === null) return "var(--muted)";
  if (correlation) {
    const alpha = 0.15 + Math.min(Math.abs(value), 1) * 0.85;
    const color = value < 0 ? "var(--destructive)" : "var(--chart-1)";
    return `color-mix(in srgb, ${color} ${alpha * 100}%, transparent)`;
  }
  const t = max === min ? 0.5 : (value - min) / (max - min);
  return `color-mix(in srgb, var(--chart-1) ${15 + t * 85}%, transparent)`;
}

function HeatmapCells({
  matrix,
  min,
  max,
  correlation,
  locale,
}: {
  matrix: Matrix;
  min: number;
  max: number;
  correlation: boolean;
  locale: string;
}) {
  const show = useChartTooltip();
  const left = 104;
  const top = 24;
  const width = 640 - left - 16;
  const height = 260 - top - 44;
  const cellW = width / matrix.x.length;
  const cellH = height / matrix.y.length;
  return (
    <>
      {matrix.x.map((label, xi) => (
        <text
          key={`x-${label}-${xi}`}
          x={left + cellW * (xi + 0.5)}
          y={top - 8}
          textAnchor="middle"
          fill="var(--muted-foreground)"
          fontSize={9}
        >
          {clipped(formatCategory(locale, label), cellW, 5)}
        </text>
      ))}
      {matrix.y.map((label, yi) => (
        <text
          key={`y-${label}-${yi}`}
          x={left - 6}
          y={top + cellH * (yi + 0.5) + 3}
          textAnchor="end"
          fill="var(--muted-foreground)"
          fontSize={9}
        >
          {clipped(label, left - 12, 6)}
        </text>
      ))}
      {matrix.x.map((xLabel, xi) =>
        matrix.y.map((yLabel, yi) => {
          const value = matrix.value(xi, yi);
          return (
            <g key={`${xLabel}-${yLabel}-${xi}-${yi}`}>
              <rect
                x={left + cellW * xi + 1}
                y={top + cellH * yi + 1}
                width={Math.max(cellW - 2, 0)}
                height={Math.max(cellH - 2, 0)}
                rx={2}
                fill={shade(value, min, max, correlation)}
                onMouseEnter={(event) => show(event, `${xLabel} · ${yLabel}`, [formatValue(locale, value)])}
              />
              {cellW > 38 && cellH > 20 && value !== null ? (
                <text
                  x={left + cellW * (xi + 0.5)}
                  y={top + cellH * (yi + 0.5) + 3}
                  textAnchor="middle"
                  fill="var(--foreground)"
                  fontSize={9}
                  pointerEvents="none"
                >
                  {formatValue(locale, Math.round(value * 100) / 100)}
                </text>
              ) : null}
            </g>
          );
        }),
      )}
      <text x={left} y={252} fill="var(--muted-foreground)" fontSize={9}>
        {formatValue(locale, min)}
      </text>
      <text x={left + width} y={252} textAnchor="end" fill="var(--muted-foreground)" fontSize={9}>
        {formatValue(locale, max)}
      </text>
    </>
  );
}

export function HeatmapPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const correlation = spec.shape === "correlation";
  const matrix = correlation ? correlationOf(spec) : matrixOf(spec);
  if (!matrix || matrix.x.length === 0 || matrix.y.length === 0) return <ChartEmpty />;
  const numbers = matrix.x.flatMap((_, xi) =>
    matrix.y.map((__, yi) => matrix.value(xi, yi)).filter((value): value is number => value !== null),
  );
  if (numbers.length === 0) return <ChartEmpty />;
  const min = correlation ? -1 : Math.min(...numbers);
  const max = correlation ? 1 : Math.max(...numbers);
  return (
    <ChartSvg viewBox="0 0 640 260" className="h-64" label={label}>
      <HeatmapCells matrix={matrix} min={min} max={max} correlation={correlation} locale={locale} />
    </ChartSvg>
  );
}
