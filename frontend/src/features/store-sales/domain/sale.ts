/** Откуда пришла продажа: бот в Telegram, сайт магазина, розница или внешний сервис. */
export type SaleChannel = "telegram" | "site" | "retail" | "api";
export type SaleStatus = "paid" | "pending" | "refunded";

export interface SaleItem {
  sku: string;
  name: string;
  quantity: number;
  price: number;
  cost: number;
}

/** Одна продажа магазина: покупатель, состав, канал и деньги. */
export interface StoreSale {
  id: string;
  number: string;
  at: number;
  channel: SaleChannel;
  customer: string;
  items: SaleItem[];
  status: SaleStatus;
  /** Ник бота для продаж из Telegram: по нему видно, какой канал принёс деньги. */
  botUsername?: string;
  manager?: string;
}

export const SALE_CHANNELS: { key: SaleChannel; label: string }[] = [
  { key: "telegram", label: "Telegram-бот" },
  { key: "site", label: "Сайт" },
  { key: "retail", label: "Розница" },
  { key: "api", label: "API" },
];

export const SALE_CHANNEL_LABELS: Record<SaleChannel, string> = {
  telegram: "Telegram-бот",
  site: "Сайт",
  retail: "Розница",
  api: "API",
};

export const SALE_STATUS_LABELS: Record<SaleStatus, string> = {
  paid: "Оплачена",
  pending: "Ожидает оплаты",
  refunded: "Возврат",
};

export const SALE_STATUS_STYLE: Record<SaleStatus, string> = {
  paid: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  pending: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  refunded: "border-border bg-muted/50 text-muted-foreground",
};

export const saleTotal = (sale: StoreSale) => sale.items.reduce((sum, item) => sum + item.quantity * item.price, 0);

export const saleCost = (sale: StoreSale) => sale.items.reduce((sum, item) => sum + item.quantity * item.cost, 0);

export const saleUnits = (sale: StoreSale) => sale.items.reduce((sum, item) => sum + item.quantity, 0);

/** Маржа продажи: выручка минус закупка. */
export const saleMargin = (sale: StoreSale) => saleTotal(sale) - saleCost(sale);

export type SaleChannelFilter = "all" | SaleChannel;
export type SalePeriod = 7 | 30 | 0;

export interface SaleFilters {
  channel: SaleChannelFilter;
  period: SalePeriod;
  query: string;
}

export const EMPTY_SALE_FILTERS: SaleFilters = { channel: "all", period: 30, query: "" };

export function filterSales(sales: StoreSale[], filters: SaleFilters): StoreSale[] {
  const needle = filters.query.trim().toLocaleLowerCase();
  const border = filters.period === 0 ? 0 : Date.now() - filters.period * 86_400_000;
  return sales
    .filter((sale) => {
      if (filters.channel !== "all" && sale.channel !== filters.channel) return false;
      if (sale.at < border) return false;
      if (!needle) return true;
      return (
        sale.number.toLocaleLowerCase().includes(needle) ||
        sale.customer.toLocaleLowerCase().includes(needle) ||
        sale.items.some(
          (item) => item.name.toLocaleLowerCase().includes(needle) || item.sku.toLocaleLowerCase().includes(needle),
        )
      );
    })
    .toSorted((left, right) => right.at - left.at);
}

export interface SaleTotals {
  paidCount: number;
  revenue: number;
  average: number;
  margin: number;
  pendingCount: number;
  refundedCount: number;
  telegramCount: number;
  telegramRevenue: number;
  telegramShare: number;
}

/** Итоги по выбранному периоду: деньги считаются по оплаченным продажам. */
export function saleTotals(sales: StoreSale[]): SaleTotals {
  const paid = sales.filter((sale) => sale.status === "paid");
  const revenue = paid.reduce((sum, sale) => sum + saleTotal(sale), 0);
  const margin = paid.reduce((sum, sale) => sum + saleMargin(sale), 0);
  const telegram = paid.filter((sale) => sale.channel === "telegram");
  const telegramRevenue = telegram.reduce((sum, sale) => sum + saleTotal(sale), 0);
  return {
    paidCount: paid.length,
    revenue,
    average: paid.length > 0 ? revenue / paid.length : 0,
    margin,
    pendingCount: sales.filter((sale) => sale.status === "pending").length,
    refundedCount: sales.filter((sale) => sale.status === "refunded").length,
    telegramCount: telegram.length,
    telegramRevenue,
    telegramShare: revenue > 0 ? telegramRevenue / revenue : 0,
  };
}
