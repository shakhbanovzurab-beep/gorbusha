import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory } from "../../domain/chart-values";
import { numeric } from "./chart-data";

/*
 * Подписи графиков recharts. Оси recharts сами занимают место под подписи, поэтому поле вокруг графика — узкое, а не
 * поле рисованных вручную графиков (там подписи стоят внутри поля, и отступ слева удваивался). Категорий до 24 —
 * подписана каждая: тесные подписи встают наклонно; больше — recharts прореживает их сам. Значения на столбцах
 * подписаны, пока столбцов немного и цифры не налезают друг на друга.
 */

export const BAR_END: [number, number, number, number] = [4, 4, 0, 0];
export const BAR_SIDE: [number, number, number, number] = [0, 4, 4, 0];
export const CARTESIAN_MARGIN = { top: 18, right: 16, bottom: 4, left: 4 };
const SHOWN_CATEGORIES = 24;
const LABELLED_BARS = 24;
const CHAR_PX = 6.5;
// Ширина области построения в узкой панели Leo: по ней решается, хватит ли места прямой подписи.
const PLOT_PX = 520;
const TILTED_HEIGHT = 64;
const BASE_HEIGHT = 208;
const MAX_HEIGHT = 640;
const ROW_PX = 14;

/** Не помещаются ли прямые подписи под своими столбцами. */
export function tilted(labels: readonly string[]): boolean {
  if (labels.length > SHOWN_CATEGORIES) return false;
  const longest = Math.max(0, ...labels.map((label) => label.length));
  return longest * CHAR_PX > PLOT_PX / Math.max(labels.length, 1);
}

/** Подписи оси категорий: все, пока их немного; наклонно, когда прямым не хватает места. */
export function categoryTicks(labels: readonly string[]) {
  if (labels.length > SHOWN_CATEGORIES) return { minTickGap: 18 };
  return tilted(labels)
    ? { interval: 0, angle: -35, textAnchor: "end" as const, height: TILTED_HEIGHT }
    : { interval: 0, minTickGap: 0 };
}

/** Высота графика: горизонтальным столбцам — по строке на ряд категории, наклонным подписям — запас снизу. */
export function plotHeight(rows: number, series: number, horizontal: boolean, slanted: boolean): number {
  if (horizontal) return Math.min(MAX_HEIGHT, Math.max(BASE_HEIGHT, rows * (series * ROW_PX + 10) + 48));
  return slanted ? BASE_HEIGHT + TILTED_HEIGHT - 24 : BASE_HEIGHT;
}

/** Ширина оси подписей горизонтальных столбцов — по самой длинной, в разумных пределах. */
export const categoryAxisWidth = (labels: readonly string[]) =>
  Math.min(180, Math.max(48, Math.max(0, ...labels.map((label) => label.length)) * CHAR_PX + 12));

/** Подписывать ли значения: столбцов немного, и они не сложены в стопку. */
export const labelled = (bars: number, stacked: boolean) => !stacked && bars <= LABELLED_BARS;

/** Корзины гистограммы: подпись диапазона и сколько значений в него попало. */
export function histogramBins(spec: ChartSpec, locale: string): { bin: string; count: number }[] {
  const key = spec.series[0]?.key;
  if (!key) return [];
  const values = spec.rows.map((row) => numeric(row[key])).filter((value): value is number => value !== null);
  if (values.length === 0) return [];
  const bins = Math.max(spec.bins ?? 12, 2);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const width = (max - min) / bins || 1;
  const counts = Array.from({ length: bins }, (_, index) => ({
    bin: `${formatCategory(locale, min + index * width)}–${formatCategory(locale, min + (index + 1) * width)}`,
    count: 0,
  }));
  for (const value of values) {
    const index = Math.min(bins - 1, Math.max(0, Math.floor((value - min) / width)));
    const bin = counts[index];
    if (bin) bin.count += 1;
  }
  return counts;
}
