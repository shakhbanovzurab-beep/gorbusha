import type { ChartSpec } from "../../domain/artifacts";
import { field, numeric } from "./chart-data";

export type Point = { x: number; y: number; value: number };

export type Grid = {
  xs: number[];
  ys: number[];
  values: number[][];
};

export const COLUMNS = 32;
export const ROWS = 20;

/** The numeric points of a long-form x/y/value chart. */
export function pointsOf(spec: ChartSpec): Point[] {
  const xKey = field(spec, "x");
  const yKey = field(spec, "y");
  const valueKey = field(spec, "value");
  const points: Point[] = [];
  for (const row of spec.rows) {
    const x = numeric(row[xKey]);
    const y = numeric(row[yKey]);
    const value = numeric(row[valueKey]);
    if (x === null || y === null || value === null) continue;
    points.push({ x, y, value });
  }
  return points;
}

function interpolate(points: Point[], x: number, y: number): number {
  let numerator = 0;
  let denominator = 0;
  for (const point of points) {
    const distance = (point.x - x) ** 2 + (point.y - y) ** 2;
    if (distance < 1e-12) return point.value;
    const weight = 1 / distance;
    numerator += point.value * weight;
    denominator += weight;
  }
  return denominator === 0 ? 0 : numerator / denominator;
}

/** A regular surface from scattered points, by inverse-distance weighting. */
export function gridOf(points: Point[]): Grid {
  const minX = Math.min(...points.map((point) => point.x));
  const maxX = Math.max(...points.map((point) => point.x));
  const minY = Math.min(...points.map((point) => point.y));
  const maxY = Math.max(...points.map((point) => point.y));
  const xs = Array.from({ length: COLUMNS }, (_, index) => minX + ((maxX - minX || 1) * index) / (COLUMNS - 1));
  const ys = Array.from({ length: ROWS }, (_, index) => minY + ((maxY - minY || 1) * index) / (ROWS - 1));
  return { xs, ys, values: ys.map((y) => xs.map((x) => interpolate(points, x, y))) };
}

/** Where an edge crosses a contour level, or null when it does not. */
export function crossing(
  level: number,
  x1: number,
  y1: number,
  z1: number,
  x2: number,
  y2: number,
  z2: number,
): [number, number] | null {
  if ((z1 - level) * (z2 - level) > 0 || z1 === z2) return null;
  const t = (level - z1) / (z2 - z1);
  return [x1 + (x2 - x1) * t, y1 + (y2 - y1) * t];
}
