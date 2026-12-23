import { searchScore } from "@/lib/search/match";
import { rankBySearch } from "@/lib/search/rank";

import type { Order, OrderStatus } from "../domain/orders";

export type OrderFilter = "all" | "new" | "active" | "shipped" | "done";

export const ORDER_FILTERS: { key: OrderFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "new", label: "Новые" },
  { key: "active", label: "В работе" },
  { key: "shipped", label: "Отправлены" },
  { key: "done", label: "Завершены" },
];

/** Стадии вкладки: список сужает сервер, счётчики вкладок — сумма этих стадий. */
export const FILTER_STATUSES: Record<OrderFilter, readonly OrderStatus[]> = {
  all: [],
  new: ["sent"],
  active: ["processing", "packed"],
  shipped: ["shipped"],
  done: ["delivered", "cancelled"],
};

/** Сколько заказов во всей истории на этой вкладке. */
export const filterCount = (counts: Record<OrderStatus, number>, filter: OrderFilter): number =>
  (filter === "all" ? Object.values(counts) : FILTER_STATUSES[filter].map((status) => counts[status])).reduce(
    (sum, count) => sum + count,
    0,
  );

const orderSearchFields = (order: Order) => [
  order.number,
  order.storeName,
  order.city,
  order.contact,
  order.phone,
  order.profile,
  order.address,
  order.telegram,
  order.comment,
  ...order.items.flatMap((item) => [item.name, item.sku]),
];

export const orderSearchScore = (order: Order, query: string) => searchScore(query, orderSearchFields(order));

/** Свежие заказы выше; при поиске сильнее совпавшие поднимаются перед ними. */
export const sortOrderResults = (orders: Order[], query: string): Order[] =>
  rankBySearch(orders, query, orderSearchFields, (left, right) => right.createdAt - left.createdAt);
