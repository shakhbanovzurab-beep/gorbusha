export type OrderStatus = "sent" | "processing" | "packed" | "shipped" | "delivered" | "cancelled";
export type PaymentStatus = "paid" | "pending";
export type DeliveryKind = "pickup" | "courier" | "transport";
/** Откуда пришёл заказ: из кабинета магазина или через открытый API. */
export type OrderSource = "cabinet" | "api";

export interface OrderItem {
  id: string;
  name: string;
  sku: string;
  /** Код страны, из которой магазин заказал товар; пусто — не названа. */
  country: string;
  quantity: number;
  price: number;
}

export interface Order {
  id: string;
  number: string;
  storeName: string;
  storeAvatarUrl?: string | null;
  city: string;
  contact: string;
  phone: string;
  profile: string;
  address: string;
  telegram: string;
  createdAt: number;
  status: OrderStatus;
  source: OrderSource;
  payment: PaymentStatus;
  delivery: DeliveryKind;
  items: OrderItem[];
  comment?: string;
}

export const ORDER_STATUSES: { key: OrderStatus; label: string }[] = [
  { key: "sent", label: "Отправлен поставщику" },
  { key: "processing", label: "Подтверждён" },
  { key: "packed", label: "Собирается" },
  { key: "shipped", label: "В пути" },
  { key: "delivered", label: "Получен" },
  { key: "cancelled", label: "Отменён" },
];

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  sent: "Отправлен поставщику",
  processing: "Подтверждён",
  packed: "Собирается",
  shipped: "В пути",
  delivered: "Получен",
  cancelled: "Отменён",
};

export const isOrderStatus = (value: unknown): value is OrderStatus =>
  typeof value === "string" && Object.hasOwn(ORDER_STATUS_LABELS, value);

export const isPaymentStatus = (value: unknown): value is PaymentStatus => value === "paid" || value === "pending";

export const ORDER_STATUS_STYLE: Record<OrderStatus, string> = {
  sent: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
  processing: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  packed:
    "border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-900 dark:bg-violet-950 dark:text-violet-400",
  shipped: "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-400",
  delivered:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  cancelled: "border-border bg-muted/50 text-muted-foreground",
};

export const ORDER_NEXT: Record<OrderStatus, OrderStatus | null> = {
  sent: "processing",
  processing: "packed",
  packed: "shipped",
  shipped: "delivered",
  delivered: null,
  cancelled: null,
};

export const ORDER_NEXT_LABEL: Record<OrderStatus, string> = {
  sent: "Принять в работу",
  processing: "Собрать заказ",
  packed: "Передать в доставку",
  shipped: "Отметить доставленным",
  delivered: "Завершён",
  cancelled: "Отменён",
};

export const ORDER_TIMELINE: OrderStatus[] = ["sent", "processing", "packed", "shipped", "delivered"];

export const orderTotal = (order: Order) => order.items.reduce((sum, item) => sum + item.quantity * item.price, 0);
export const orderUnits = (order: Order) => order.items.reduce((sum, item) => sum + item.quantity, 0);
