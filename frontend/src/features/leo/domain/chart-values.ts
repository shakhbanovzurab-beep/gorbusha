import type { ChartSeries, ChartSpec } from "./artifacts";

/*
 * Подписи и цвета графика Leo. Строки графика посчитал инструмент; здесь их только называют —
 * числа, даты и компактные деления берут локаль ответа, а не язык админки.
 */

// Категориальные цвета темы по порядку серий, без повторов: серий у инструментов не больше пяти.
const SERIES_COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

const numbers = new Map<string, Intl.NumberFormat>();
const compact = new Map<string, Intl.NumberFormat>();
const days = new Map<string, Intl.DateTimeFormat>();

const numberFormat = (locale: string) => {
  let format = numbers.get(locale);
  if (!format) {
    format = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 });
    numbers.set(locale, format);
  }
  return format;
};

const compactFormat = (locale: string) => {
  let format = compact.get(locale);
  if (!format) {
    format = new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 1 });
    compact.set(locale, format);
  }
  return format;
};

const dayFormat = (locale: string) => {
  let format = days.get(locale);
  if (!format) {
    format = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "UTC" });
    days.set(locale, format);
  }
  return format;
};

export type ChartCell = ChartSpec["rows"][number][string];

/** Значение ячейки: число в локали ответа, пустое — тире. */
export function formatValue(locale: string, value: ChartCell | undefined): string {
  if (value === null || value === undefined) return "—";
  return typeof value === "number" ? numberFormat(locale).format(value) : value;
}

/** Деление оси значений: 0, 950, 1,2 тыс. */
export const formatTick = (locale: string, value: number): string => compactFormat(locale).format(value);

/** Подпись по оси x: день — «26 окт.», остальное как есть. */
export function formatCategory(locale: string, value: ChartCell | undefined): string {
  if (typeof value === "string" && ISO_DAY.test(value)) {
    return dayFormat(locale).format(new Date(`${value}T00:00:00Z`));
  }
  return formatValue(locale, value);
}

/** День календаря в локали ответа: «26 окт.» — для осей Гантта и свечей. */
export function formatDay(locale: string, date: Date): string {
  return dayFormat(locale).format(date);
}

/** Цвет серии по её месту в спецификации: он следует за серией, а не за её величиной. */
export const seriesColor = (index: number): string => SERIES_COLORS[index] ?? "var(--muted-foreground)";

/** Конфигурация shadcn-графика: подпись и цвет каждой серии. */
export function seriesConfig(series: readonly ChartSeries[]) {
  return Object.fromEntries(series.map((item, index) => [item.key, { label: item.label, color: seriesColor(index) }]));
}
