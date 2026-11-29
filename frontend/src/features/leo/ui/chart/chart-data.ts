import type { ChartSpec } from "../../domain/artifacts";

export type ChartRow = ChartSpec["rows"][number];
export type ChartValue = string | number | null;

/** A finite number of a cell, or null for anything else. */
export const numeric = (value: ChartValue | undefined): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

export const labelOf = (value: ChartValue | undefined): string =>
  value === null || value === undefined ? "" : String(value);

export const xKey = (spec: ChartSpec): string => spec.x ?? "x";

/** The column of a special chart role (open, source, start…) or the role's own name. */
export const field = (spec: ChartSpec, role: string, fallback = role): string => spec.fields?.[role] ?? fallback;

export const series = (spec: ChartSpec) => spec.series;

export const sortedValues = (values: number[]): number[] => [...values].sort((a, b) => a - b);

/** Whether every series value of the row is an integer, for an axis without decimals. */
export const isIntegerRow =
  (spec: ChartSpec) =>
  (row: ChartSpec["rows"][number]): boolean =>
    spec.series.every((item) => Number.isInteger(numeric(row[item.key]) ?? 0));

/** A linearly interpolated quantile of the values, or null for an empty list. */
export function quantile(values: number[], q: number): number | null {
  if (values.length === 0) return null;
  const sorted = sortedValues(values);
  const position = (sorted.length - 1) * q;
  const lower = Math.floor(position);
  const upper = Math.ceil(position);
  if (lower === upper) return sorted[lower] ?? null;
  const weight = position - lower;
  return (sorted[lower] ?? 0) * (1 - weight) + (sorted[upper] ?? 0) * weight;
}

export type BoxStats = {
  min: number;
  q1: number;
  median: number;
  q3: number;
  max: number;
  outliers: number[];
  values: number[];
};

/** The five-number summary of a box plot and the values beyond its 1.5 IQR whiskers. */
export function boxStats(values: number[]): BoxStats | null {
  const clean = values.filter(Number.isFinite);
  if (clean.length === 0) return null;
  const q1 = quantile(clean, 0.25) ?? clean[0]!;
  const median = quantile(clean, 0.5) ?? clean[0]!;
  const q3 = quantile(clean, 0.75) ?? clean[0]!;
  const spread = q3 - q1;
  const low = q1 - spread * 1.5;
  const high = q3 + spread * 1.5;
  const inside = clean.filter((value) => value >= low && value <= high);
  return {
    min: Math.min(...inside),
    q1,
    median,
    q3,
    max: Math.max(...inside),
    outliers: clean.filter((value) => value < low || value > high),
    values: clean,
  };
}

/** Pearson's r of two equally long numeric lists, or null when one does not vary. */
export function pearson(left: number[], right: number[]): number | null {
  const count = Math.min(left.length, right.length);
  if (count < 2) return null;
  const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
  const lMean = mean(left.slice(0, count));
  const rMean = mean(right.slice(0, count));
  let numerator = 0;
  let lSquare = 0;
  let rSquare = 0;
  for (let index = 0; index < count; index += 1) {
    const l = left[index]! - lMean;
    const r = right[index]! - rMean;
    numerator += l * r;
    lSquare += l * l;
    rSquare += r * r;
  }
  const denominator = Math.sqrt(lSquare * rSquare);
  return denominator === 0 ? null : numerator / denominator;
}

/** Paired values of two series: rows where either value is missing are skipped together. */
export function pairs(rows: ChartRow[], leftKey: string, rightKey: string): { left: number[]; right: number[] } {
  const left: number[] = [];
  const right: number[] = [];
  for (const row of rows) {
    const l = numeric(row[leftKey]);
    const r = numeric(row[rightKey]);
    if (l === null || r === null) continue;
    left.push(l);
    right.push(r);
  }
  return { left, right };
}

/** The domain of the values with a little air above and below; never zero-width. */
export function niceDomain(values: number[]): [number, number] {
  if (values.length === 0) return [0, 1];
  const min = Math.min(...values);
  const max = Math.max(...values);
  if (min === max) return [min - 1, max + 1];
  const padding = (max - min) * 0.08;
  return [min - padding, max + padding];
}

/** Evenly spaced ticks of the domain. */
export function ticks(domain: [number, number], count = 5): number[] {
  const [min, max] = domain;
  return Array.from({ length: count }, (_, index) => min + ((max - min) * index) / (count - 1));
}

/** A date from an ISO day, an ISO timestamp or a timestamp in milliseconds. */
export function dateOf(value: ChartValue | undefined): Date | null {
  if (typeof value === "number") {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
  }
  if (typeof value !== "string" || value.trim() === "") return null;
  const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T00:00:00Z` : value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** The number of days between two dates, at least one for a same-day bar. */
export function daysBetween(start: Date, end: Date): number {
  return Math.max((end.getTime() - start.getTime()) / 86_400_000, 1);
}

/** A kernel density estimate of the values, sampled at `count` points across the domain. */
export function density(values: number[], domain: [number, number], count = 40): number[] {
  if (values.length === 0) return [];
  const sorted = sortedValues(values);
  const q1 = quantile(sorted, 0.25) ?? sorted[0]!;
  const q3 = quantile(sorted, 0.75) ?? sorted[0]!;
  const spread = q3 - q1 || 1;
  const bandwidth = Math.max(0.9 * Math.min(spread / 1.34, spread) * values.length ** -0.2, 1e-6);
  const normal = 1 / Math.sqrt(2 * Math.PI);
  return Array.from({ length: count }, (_, index) => {
    const at = domain[0] + ((domain[1] - domain[0]) * index) / (count - 1);
    const sum = sorted.reduce((total, value) => {
      const z = (at - value) / bandwidth;
      return total + Math.exp(-0.5 * z * z) * normal;
    }, 0);
    return sum / (sorted.length * bandwidth);
  });
}

/** The longest prefix of a label that fits a cell of `width` pixels at 9px. */
export const clipped = (label: string, width: number, perChar = 6): string =>
  label.length * perChar <= width ? label : `${label.slice(0, Math.max(Math.floor(width / perChar) - 1, 1))}…`;
