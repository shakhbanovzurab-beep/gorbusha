import { matchesSearch, searchScore } from "@/lib/search/match";
import { rankBySearch } from "@/lib/search/rank";

export type StoreOrderStatus = "draft" | "sent" | "processing" | "packed" | "shipped" | "delivered" | "cancelled";
export type StorePaymentStatus = "paid" | "pending";
export type StoreDeliveryKind = "pickup" | "courier" | "transport";

export interface StoreOrderItem {
  id: string;
  /** The catalogue product id, so the same product added twice merges into one line. */
  productKey?: string;
  name: string;
  sku: string | null;
  quantity: number;
  price: number;
  supplierId?: string;
  supplierName?: string;
}

/** A purchase order the shop places with one supplier. */
export interface StoreOrder {
  id: string;
  number: string;
  supplierId: string;
  supplierName: string;
  supplierAvatarUrl?: string | null;
  createdAt: number;
  expectedAt: number | null;
  status: StoreOrderStatus;
  payment: StorePaymentStatus;
  delivery: StoreDeliveryKind;
  items: StoreOrderItem[];
  comment?: string;
}

export const STORE_ORDER_STATUSES: { key: StoreOrderStatus; label: string }[] = [
  { key: "draft", label: "Черновик" },
  { key: "sent", label: "Отправлен поставщику" },
  { key: "processing", label: "Подтверждён" },
  { key: "packed", label: "Собирается" },
  { key: "shipped", label: "В пути" },
  { key: "delivered", label: "Получен" },
  { key: "cancelled", label: "Отменён" },
];

export const STORE_ORDER_STATUS_LABELS: Record<StoreOrderStatus, string> = {
  draft: "Черновик",
  sent: "Отправлен поставщику",
  processing: "Подтверждён",
  packed: "Собирается",
  shipped: "В пути",
  delivered: "Получен",
  cancelled: "Отменён",
};

export const isStoreOrderStatus = (value: unknown): value is StoreOrderStatus =>
  typeof value === "string" && Object.hasOwn(STORE_ORDER_STATUS_LABELS, value);

export const isStorePaymentStatus = (value: unknown): value is StorePaymentStatus =>
  value === "paid" || value === "pending";

export const STORE_ORDER_STATUS_STYLE: Record<StoreOrderStatus, string> = {
  draft: "border-border bg-muted/50 text-muted-foreground",
  sent: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
  processing: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  packed:
    "border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-900 dark:bg-violet-950 dark:text-violet-400",
  shipped: "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-400",
  delivered:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  cancelled: "border-border bg-muted/50 text-muted-foreground",
};

export const STORE_ORDER_NEXT: Record<StoreOrderStatus, StoreOrderStatus | null> = {
  draft: null,
  sent: null,
  processing: null,
  packed: null,
  shipped: "delivered",
  delivered: null,
  cancelled: null,
};

export const STORE_ORDER_NEXT_LABEL: Record<StoreOrderStatus, string> = {
  draft: "Отправить поставщику",
  sent: "Ждём подтверждения",
  processing: "Готовится к отгрузке",
  packed: "Готовится к отгрузке",
  shipped: "Получить заказ",
  delivered: "Заказ получен",
  cancelled: "Заказ отменён",
};

export const STORE_ORDER_TIMELINE: StoreOrderStatus[] = ["sent", "processing", "packed", "shipped", "delivered"];

export const STORE_ORDER_FILTERS = [
  { key: "all", label: "Все" },
  { key: "draft", label: "Черновики" },
  { key: "active", label: "В работе" },
  { key: "shipped", label: "В пути" },
  { key: "done", label: "Завершены" },
] as const;

export type StoreOrderFilter = (typeof STORE_ORDER_FILTERS)[number]["key"];

export const storeOrderTotal = (order: StoreOrder) =>
  order.items.reduce((sum, item) => sum + item.quantity * item.price, 0);

export const storeOrderUnits = (order: StoreOrder) => order.items.reduce((sum, item) => sum + item.quantity, 0);

export const itemSupplierId = (order: StoreOrder, item: StoreOrderItem) => item.supplierId ?? order.supplierId;
export const itemSupplierName = (order: StoreOrder, item: StoreOrderItem) => item.supplierName ?? order.supplierName;

const suppliersWord = (count: number) => {
  const lastTwo = count % 100;
  const last = count % 10;
  if (last === 1 && lastTwo !== 11) return "поставщик";
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return "поставщика";
  return "поставщиков";
};

export function storeOrderSupplierNames(order: StoreOrder) {
  return [...new Set(order.items.map((item) => itemSupplierName(order, item)).filter(Boolean))];
}

export function storeOrderSupplierLabel(order: StoreOrder) {
  const names = storeOrderSupplierNames(order);
  if (names.length === 0) return order.supplierName;
  if (names.length === 1) return names[0] ?? order.supplierName;
  return `${names.length} ${suppliersWord(names.length)}`;
}

export const isMixedOrder = (order: StoreOrder) => storeOrderSupplierNames(order).length > 1;

export const matchesStoreOrderFilter = (order: StoreOrder, filter: StoreOrderFilter) => {
  if (filter === "all") return true;
  if (filter === "draft") return order.status === "draft";
  if (filter === "active") return order.status === "sent" || order.status === "processing" || order.status === "packed";
  if (filter === "shipped") return order.status === "shipped";
  return order.status === "delivered" || order.status === "cancelled";
};

const orderSearchFields = (order: StoreOrder) => [
  order.number,
  order.supplierName,
  order.comment,
  ...order.items.flatMap((item) => [item.name, item.sku, item.supplierName]),
];

export const storeOrderSearchScore = (order: StoreOrder, query: string) => searchScore(query, orderSearchFields(order));

export const matchesStoreOrderQuery = (order: StoreOrder, query: string) =>
  matchesSearch(query, orderSearchFields(order));

/** Свежие закупки выше; при поиске сильнее совпавшие поднимаются перед ними. */
export const sortStoreOrderResults = (orders: StoreOrder[], query: string): StoreOrder[] =>
  rankBySearch(orders, query, orderSearchFields, (left, right) => right.createdAt - left.createdAt);

/** Позиции черновика, совпавшие с запросом, сильнее совпавшие выше. */
export function matchingStoreOrderItems(order: StoreOrder, items: StoreOrderItem[], query: string): StoreOrderItem[] {
  const needle = query.trim();
  if (!needle) return items;
  const fields = (item: StoreOrderItem) => [item.name, item.sku, item.supplierName ?? order.supplierName];
  return items
    .filter((item) => matchesSearch(needle, fields(item)))
    .toSorted((left, right) => searchScore(needle, fields(right)) - searchScore(needle, fields(left)));
}

export const storeOrderStats = (orders: StoreOrder[]) => ({
  draft: orders.filter((order) => order.status === "draft").length,
  active: orders.filter(
    (order) => order.status === "sent" || order.status === "processing" || order.status === "packed",
  ).length,
  shipped: orders.filter((order) => order.status === "shipped").length,
  done: orders.filter((order) => order.status === "delivered" || order.status === "cancelled").length,
});
