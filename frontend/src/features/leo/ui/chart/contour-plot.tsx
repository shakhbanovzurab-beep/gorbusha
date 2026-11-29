// biome-ignore-all lint/a11y/noStaticElementInteractions: an SVG hover is a pointer aid; the table shows the same values in text.
"use client";

import { useLocale } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { formatTick, formatValue } from "../../domain/chart-values";
import { CHART_HEIGHT, CHART_WIDTH } from "./chart-geometry";
import { ChartEmpty, ChartSvg, useChartTooltip } from "./chart-svg";
import { COLUMNS, crossing, type Grid, gridOf, pointsOf, ROWS } from "./contour-grid";

const LEFT = 58;
const TOP = 18;
const RIGHT = 18;
const BOTTOM = 40;
const LEVELS = 4;

function ContourCells({ grid }: { grid: Grid }) {
  const locale = useLocale();
  const show = useChartTooltip();
  const { xs, ys, values } = grid;
  const flat = values.flat();
  const min = Math.min(...flat);
  const max = Math.max(...flat);
  const span = max - min || 1;
  const width = CHART_WIDTH - LEFT - RIGHT;
  const height = CHART_HEIGHT - TOP - BOTTOM;
  const cellW = width / (COLUMNS - 1);
  const cellH = height / (ROWS - 1);
  const sx = (x: number) => LEFT + ((x - xs[0]!) / (xs[COLUMNS - 1]! - xs[0]! || 1)) * width;
  const sy = (y: number) => TOP + height - ((y - ys[0]!) / (ys[ROWS - 1]! - ys[0]! || 1)) * height;
  return (
    <>
      {ys.slice(0, -1).map((y, yi) =>
        xs.slice(0, -1).map((x, xi) => {
          const value = values[yi]![xi]!;
          const t = (value - min) / span;
          return (
            <rect
              key={`${xi}-${yi}`}
              x={LEFT + xi * cellW}
              y={TOP + (ROWS - 2 - yi) * cellH}
              width={cellW + 0.5}
              height={cellH + 0.5}
              fill={`color-mix(in srgb, var(--chart-1) ${10 + t * 90}%, transparent)`}
              onMouseEnter={(event) =>
                show(event, `${formatValue(locale, x)} · ${formatValue(locale, y)}`, [formatValue(locale, value)])
              }
            />
          );
        }),
      )}
      {Array.from({ length: LEVELS }, (_, index) => {
        const level = min + (span * (index + 1)) / (LEVELS + 1);
        return (
          <g key={`level-${index}`}>
            {ys.slice(0, -1).flatMap((y, yi) =>
              xs.slice(0, -1).flatMap((x, xi) => {
                const x2 = xs[xi + 1]!;
                const y2 = ys[yi + 1]!;
                const z00 = values[yi]![xi]!;
                const z10 = values[yi]![xi + 1]!;
                const z01 = values[yi + 1]![xi]!;
                const z11 = values[yi + 1]![xi + 1]!;
                const points = [
                  crossing(level, sx(x), sy(y), z00, sx(x2), sy(y), z10),
                  crossing(level, sx(x2), sy(y), z10, sx(x2), sy(y2), z11),
                  crossing(level, sx(x2), sy(y2), z11, sx(x), sy(y2), z01),
                  crossing(level, sx(x), sy(y2), z01, sx(x), sy(y), z00),
                ].filter((point): point is [number, number] => point !== null);
                return points.length === 2
                  ? [
                      <line
                        key={`${xi}-${yi}`}
                        x1={points[0]![0]}
                        y1={points[0]![1]}
                        x2={points[1]![0]}
                        y2={points[1]![1]}
                        stroke="var(--background)"
                        strokeWidth={1.2}
                      />,
                    ]
                  : points.length === 4
                    ? [
                        <line
                          key={`${xi}-${yi}-a`}
                          x1={points[0]![0]}
                          y1={points[0]![1]}
                          x2={points[1]![0]}
                          y2={points[1]![1]}
                          stroke="var(--background)"
                          strokeWidth={1.2}
                        />,
                        <line
                          key={`${xi}-${yi}-b`}
                          x1={points[2]![0]}
                          y1={points[2]![1]}
                          x2={points[3]![0]}
                          y2={points[3]![1]}
                          stroke="var(--background)"
                          strokeWidth={1.2}
                        />,
                      ]
                    : [];
              }),
            )}
          </g>
        );
      })}
      {Array.from({ length: 4 }, (_, index) => {
        const x = xs[0]! + ((xs[COLUMNS - 1]! - xs[0]!) * index) / 3;
        return (
          <text
            key={`x-${index}`}
            x={sx(x)}
            y={CHART_HEIGHT - BOTTOM + 20}
            textAnchor="middle"
            fill="var(--muted-foreground)"
            fontSize={9}
          >
            {formatTick(locale, x)}
          </text>
        );
      })}
      {Array.from({ length: 4 }, (_, index) => {
        const y = ys[0]! + ((ys[ROWS - 1]! - ys[0]!) * index) / 3;
        return (
          <text
            key={`y-${index}`}
            x={LEFT - 6}
            y={sy(y) + 3}
            textAnchor="end"
            fill="var(--muted-foreground)"
            fontSize={9}
          >
            {formatTick(locale, y)}
          </text>
        );
      })}
    </>
  );
}

export function ContourPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const points = pointsOf(spec);
  if (new Set(points.map((point) => point.x)).size < 2) return <ChartEmpty />;
  if (new Set(points.map((point) => point.y)).size < 2) return <ChartEmpty />;
  const grid = gridOf(points);
  return (
    <ChartSvg viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} label={label}>
      <ContourCells grid={grid} />
    </ChartSvg>
  );
}
