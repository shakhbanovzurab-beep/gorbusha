/** The revenue dashboard's shapes and labels; every number comes from `/v1/analytics/dashboard`. */

export type RevenuePeriod = "day" | "week" | "month" | "year" | "all";

export interface RevenuePoint {
  label: string;
  amount: number;
}

export interface RevenueReport {
  points: RevenuePoint[];
  total: number;
  previous: number;
  delta: number | null;
}

const MONTH = new Intl.DateTimeFormat("ru-RU", { month: "short" });
const SHORT_DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });

/** A business day as the chart labels it: a month for the year, a short date otherwise. */
export function pointLabel(day: string, period: RevenuePeriod) {
  const date = new Date(`${day}T00:00:00`);
  return period === "year" || period === "all" ? MONTH.format(date) : SHORT_DATE.format(date);
}
