// biome-ignore-all lint/a11y/noStaticElementInteractions: an SVG hover is a pointer aid; the table shows the same values in text.
"use client";

import { useTranslations } from "use-intl";

import { formatValue } from "../../domain/chart-values";
import { chartColor } from "./chart-colors";
import { boxStats, density } from "./chart-data";
import { band, PLOT_WIDTH, yScale } from "./chart-geometry";
import type { useChartTooltip } from "./chart-svg";
import type { Group } from "./distribution-groups";

type ShapeProps = {
  group: Group;
  count: number;
  domain: [number, number];
  locale: string;
  show: ReturnType<typeof useChartTooltip>;
};

function tips(
  stats: NonNullable<ReturnType<typeof boxStats>>,
  locale: string,
  min: string,
  median: string,
  max: string,
) {
  return [
    `${min} ${formatValue(locale, stats.min)}`,
    `${median} ${formatValue(locale, stats.median)}`,
    `${max} ${formatValue(locale, stats.max)}`,
  ];
}

export function BoxShape({ group, count, domain, locale, show }: ShapeProps) {
  const t = useTranslations("leo");
  const stats = boxStats(group.values);
  if (!stats) return null;
  const scale = yScale(domain);
  const center = band(count)(group.index);
  const width = Math.min((PLOT_WIDTH / Math.max(count, 1)) * 0.56, 54);
  const color = chartColor(group.index);
  const tooltip = (event: { clientX: number; clientY: number }) =>
    show(event, group.label, tips(stats, locale, t("chart.stat.min"), t("chart.stat.median"), t("chart.stat.max")));
  return (
    <g onMouseEnter={tooltip} onMouseMove={tooltip}>
      <line x1={center} x2={center} y1={scale(stats.max)} y2={scale(stats.min)} stroke={color} strokeWidth={1.5} />
      <line
        x1={center - width / 4}
        x2={center + width / 4}
        y1={scale(stats.max)}
        y2={scale(stats.max)}
        stroke={color}
        strokeWidth={1.5}
      />
      <line
        x1={center - width / 4}
        x2={center + width / 4}
        y1={scale(stats.min)}
        y2={scale(stats.min)}
        stroke={color}
        strokeWidth={1.5}
      />
      <rect
        x={center - width / 2}
        y={scale(stats.q3)}
        width={width}
        height={Math.max(scale(stats.q1) - scale(stats.q3), 1)}
        rx={2}
        fill={color}
        fillOpacity={0.28}
        stroke={color}
        strokeWidth={1.5}
      />
      <line
        x1={center - width / 2}
        x2={center + width / 2}
        y1={scale(stats.median)}
        y2={scale(stats.median)}
        stroke={color}
        strokeWidth={2.5}
      />
      {stats.outliers.map((value, index) => (
        <circle
          key={`${value}-${index}`}
          cx={center}
          cy={scale(value)}
          r={2.5}
          fill="var(--background)"
          stroke={color}
          strokeWidth={1.5}
        />
      ))}
    </g>
  );
}

export function ViolinShape({ group, count, domain, locale, show }: ShapeProps) {
  const t = useTranslations("leo");
  const stats = boxStats(group.values);
  if (!stats) return null;
  const scale = yScale(domain);
  const points = density(group.values, domain);
  const peak = Math.max(...points, 1e-9);
  const center = band(count)(group.index);
  const half = Math.min((PLOT_WIDTH / Math.max(count, 1)) * 0.36, 40);
  const left = points.map((value, index) => {
    const y = domain[0] + ((domain[1] - domain[0]) * index) / (points.length - 1);
    return `${center - (value / peak) * half},${scale(y)}`;
  });
  const right = points
    .map((value, index) => {
      const y = domain[0] + ((domain[1] - domain[0]) * index) / (points.length - 1);
      return `${center + (value / peak) * half},${scale(y)}`;
    })
    .reverse();
  const color = chartColor(group.index);
  const tooltip = (event: { clientX: number; clientY: number }) =>
    show(event, group.label, tips(stats, locale, t("chart.stat.min"), t("chart.stat.median"), t("chart.stat.max")));
  return (
    <g onMouseEnter={tooltip} onMouseMove={tooltip}>
      <path
        d={`M ${[...left, ...right].join(" L ")} Z`}
        fill={color}
        fillOpacity={0.22}
        stroke={color}
        strokeWidth={1.5}
      />
      <line
        x1={center - half / 3}
        x2={center + half / 3}
        y1={scale(stats.median)}
        y2={scale(stats.median)}
        stroke={color}
        strokeWidth={2}
      />
      <circle cx={center} cy={scale(stats.median)} r={2} fill={color} />
    </g>
  );
}
