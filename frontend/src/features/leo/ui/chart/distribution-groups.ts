import type { ChartSpec } from "../../domain/artifacts";
import { labelOf, numeric } from "./chart-data";

export type Group = { label: string; values: number[]; index: number };

/** The boxes of a chart: repeated x values group rows, distinct x values give a box per series. */
export function groupsOf(spec: ChartSpec): Group[] {
  const valueKey = spec.fields?.value ?? spec.series[0]?.key;
  if (!valueKey) return [];
  const groupKey = spec.fields?.group ?? spec.x;
  const labels = groupKey ? spec.rows.map((row) => labelOf(row[groupKey])) : [];
  const repeated = groupKey !== undefined && new Set(labels).size < labels.length;
  if (repeated) {
    const grouped = new Map<string, number[]>();
    for (const [index, row] of spec.rows.entries()) {
      const value = numeric(row[valueKey]);
      if (value === null) continue;
      const key = labels[index] || String(index + 1);
      grouped.set(key, [...(grouped.get(key) ?? []), value]);
    }
    return [...grouped].map(([label, values], index) => ({ label, values, index }));
  }
  if (spec.series.length > 1 || !groupKey) {
    return spec.series
      .map((item, index) => ({
        label: item.label,
        values: spec.rows.map((row) => numeric(row[item.key])).filter((value): value is number => value !== null),
        index,
      }))
      .filter((group) => group.values.length > 0);
  }
  return [
    {
      label: spec.series[0]?.label ?? labelOf(spec.rows[0]?.[groupKey]),
      values: spec.rows.map((row) => numeric(row[valueKey])).filter((value): value is number => value !== null),
      index: 0,
    },
  ];
}
