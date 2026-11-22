import { PERIODS, type Period, TRANSACTION_STATUSES, type TransactionStatus, type TransactionsQuery } from "./contract";

export const DEFAULT_PERIOD: Period = "30d";
export const PAGE_SIZE = 20;

const isStatus = (value: string | null): value is TransactionStatus =>
  TRANSACTION_STATUSES.some((status) => status === value);
const isPeriod = (value: string | null): value is Period => PERIODS.some((period) => period === value);

/** Reads `?status=&period=&page=`; the platform is paid in rubles, so there is no currency filter. */
export function parseTransactionsQuery(params: { get: (name: string) => string | null }): TransactionsQuery {
  const status = params.get("status");
  const period = params.get("period");
  const page = Number.parseInt(params.get("page") ?? "", 10);
  return {
    status: isStatus(status) ? status : undefined,
    period: isPeriod(period) ? period : DEFAULT_PERIOD,
    page: Number.isFinite(page) && page > 0 ? page : 1,
  };
}

/** The query string for a query, leaving out defaults so URLs stay short. */
export function transactionsSearch(query: TransactionsQuery): string {
  const params = new URLSearchParams();
  if (query.status) params.set("status", query.status);
  if (query.period !== DEFAULT_PERIOD) params.set("period", query.period);
  if (query.currency) params.set("currency", query.currency);
  if (query.page > 1) params.set("page", String(query.page));
  const search = params.toString();
  return search ? `?${search}` : "";
}
