export interface SpendPoint {
  label: string;
  amount: number;
}

/** The shop's purchasing over the last twelve months, in rubles (demo scale for the connected shop). */
const MONTHLY_WEIGHTS = [0.74, 0.81, 0.77, 0.86, 0.9, 0.88, 0.95, 0.99, 1.02, 1.08, 1.13, 1.21];
const MONTHLY_BASE = 1_920_000;
const MONTH = new Intl.DateTimeFormat("ru-RU", { month: "short" });

/** Twelve points ending with the current month, so the dashboard always reads as "now". */
export function spendPoints(now = new Date()): SpendPoint[] {
  return MONTHLY_WEIGHTS.map((weight, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - (MONTHLY_WEIGHTS.length - 1 - index), 1);
    return { label: MONTH.format(date), amount: Math.round(MONTHLY_BASE * weight) };
  });
}

/** A stand-in for the previous year's total, for the delta in the spend card. */
export function previousSpendTotal(total: number) {
  return Math.round(total * 0.86);
}
