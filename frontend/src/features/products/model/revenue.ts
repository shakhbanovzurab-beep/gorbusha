import {
  dayKey,
  REVENUE_DEPARTMENTS,
  REVENUE_DIRECTIONS,
  REVENUE_EMPLOYEES,
  revenueRecords,
  startOfDay,
} from "./revenue-demo";

export type RevenuePeriod = "day" | "week" | "month" | "year";
export type RevenueDimension = "employee" | "department" | "direction";

export interface RevenueRecord {
  date: string;
  employeeId: string;
  departmentId: string;
  directionId: string;
  amount: number;
}

export interface RevenueFilters {
  employees: string[];
  departments: string[];
  directions: string[];
}

export const EMPTY_REVENUE_FILTERS: RevenueFilters = { employees: [], departments: [], directions: [] };

const matches = (selected: readonly string[], id: string) => selected.length === 0 || selected.includes(id);

const filtered = (filters: RevenueFilters) =>
  revenueRecords().filter(
    (record) =>
      matches(filters.employees, record.employeeId) &&
      matches(filters.departments, record.departmentId) &&
      matches(filters.directions, record.directionId),
  );

const sumOn = (records: RevenueRecord[], date: string) =>
  records.reduce((sum, record) => (record.date === date ? sum + record.amount : sum), 0);

const sumBetween = (records: RevenueRecord[], from: string, to: string) =>
  records.reduce((sum, record) => (record.date >= from && record.date <= to ? sum + record.amount : sum), 0);

const SHORT_DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
const MONTH = new Intl.DateTimeFormat("ru-RU", { month: "short" });
const shortDate = (date: Date) => SHORT_DATE.format(date);
const monthLabel = (date: Date) => MONTH.format(date);
const addDays = (date: Date, days: number) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);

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

const HOUR_WEIGHTS = [0.02, 0.03, 0.05, 0.07, 0.09, 0.12, 0.15, 0.14, 0.11, 0.09, 0.07, 0.06];

/** The chart and the total for a period, plus the same window one step back for the delta. */
export function revenueReport(period: RevenuePeriod, filters: RevenueFilters, now: Date): RevenueReport {
  const records = filtered(filters);
  const today = startOfDay(now);
  const todayKey = dayKey(today);

  if (period === "year") {
    const points: RevenuePoint[] = [];
    let total = 0;
    let previous = 0;
    for (let index = 11; index >= 0; index -= 1) {
      const start = new Date(today.getFullYear(), today.getMonth() - index, 1);
      const end = new Date(today.getFullYear(), today.getMonth() - index + 1, 0);
      const amount = sumBetween(records, dayKey(start), dayKey(end));
      points.push({ label: monthLabel(start), amount });
      total += amount;
    }
    for (let index = 23; index >= 12; index -= 1) {
      const start = new Date(today.getFullYear(), today.getMonth() - index, 1);
      const end = new Date(today.getFullYear(), today.getMonth() - index + 1, 0);
      previous += sumBetween(records, dayKey(start), dayKey(end));
    }
    return { points, total, previous, delta: previous > 0 ? ((total - previous) / previous) * 100 : null };
  }

  const days = period === "day" ? 1 : period === "week" ? 7 : 30;
  const start = addDays(today, -(days - 1));
  const previousStart = addDays(start, -days);
  const previousEnd = addDays(start, -1);
  const total = sumBetween(records, dayKey(start), todayKey);
  const previous = sumBetween(records, dayKey(previousStart), dayKey(previousEnd));

  if (period === "day") {
    const points = HOUR_WEIGHTS.map((weight, index) => ({
      label: `${String(9 + index).padStart(2, "0")}:00`,
      amount: Math.round(total * weight),
    }));
    return { points, total, previous, delta: previous > 0 ? ((total - previous) / previous) * 100 : null };
  }

  const points = Array.from({ length: days }, (_, index) => {
    const date = addDays(start, index);
    return { label: shortDate(date), amount: sumOn(records, dayKey(date)) };
  });
  return { points, total, previous, delta: previous > 0 ? ((total - previous) / previous) * 100 : null };
}

export interface RevenueRow {
  key: string;
  label: string;
  amount: number;
}

/** Revenue for the period grouped by one dimension, largest first. */
export function revenueStructure(
  period: RevenuePeriod,
  filters: RevenueFilters,
  dimension: RevenueDimension,
  now: Date,
): RevenueRow[] {
  const records = filtered(filters);
  const today = startOfDay(now);
  let from: Date;
  if (period === "year") from = new Date(today.getFullYear(), today.getMonth() - 11, 1);
  else from = addDays(today, -(period === "day" ? 0 : period === "week" ? 6 : 29));
  const fromKey = dayKey(from);
  const todayKey = dayKey(today);
  const source =
    dimension === "employee"
      ? REVENUE_EMPLOYEES
      : dimension === "department"
        ? REVENUE_DEPARTMENTS
        : REVENUE_DIRECTIONS;
  const field = dimension === "employee" ? "employeeId" : dimension === "department" ? "departmentId" : "directionId";
  const amounts = new Map<string, number>();
  for (const record of records) {
    if (record.date < fromKey || record.date > todayKey) continue;
    amounts.set(record[field], (amounts.get(record[field]) ?? 0) + record.amount);
  }
  return source
    .map((item) => ({ key: item.id, label: item.name, amount: amounts.get(item.id) ?? 0 }))
    .filter((row) => row.amount > 0)
    .sort((left, right) => right.amount - left.amount);
}
