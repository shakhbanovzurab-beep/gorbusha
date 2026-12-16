/** Откуда пришла продажа: бот в Telegram или ручная запись офлайн-продажи. */
export type SaleChannel = "telegram" | "manual" | "site" | "retail" | "api";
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
  /** Причина смены статуса: например, почему покупатель вернул товар. */
  statusReason?: string;
  /** Ник бота для продаж из Telegram: по нему видно, какой канал принёс деньги. */
  botUsername?: string;
  manager?: string;
  /** Контакты покупателя из Telegram-заявки. */
  customerPhone?: string;
  customerUsername?: string;
  customerAddress?: string;
}

export const SALE_CHANNELS: { key: SaleChannel; label: string }[] = [
  { key: "telegram", label: "Telegram-бот" },
  { key: "manual", label: "Вручную" },
];

export const SALE_CHANNEL_LABELS: Record<SaleChannel, string> = {
  telegram: "Telegram-бот",
  manual: "Вручную",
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

/** Окно выборки: день, неделя, месяц, год или вся история. */
export type SalePeriod = 1 | 7 | 30 | 365 | 0;

export const SALE_PERIODS: { value: SalePeriod; label: string }[] = [
  { value: 1, label: "День" },
  { value: 7, label: "Неделя" },
  { value: 30, label: "Месяц" },
  { value: 365, label: "Год" },
  { value: 0, label: "Всё время" },
];

/** The period and the search of the sales table. */
export interface SaleFilters {
  period: SalePeriod;
  query: string;
}

export const DEFAULT_SALE_FILTERS: SaleFilters = { period: 30, query: "" };

/** Итоги выборки: деньги считаются по оплаченным продажам. */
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
