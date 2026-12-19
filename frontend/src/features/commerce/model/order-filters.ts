import { matchesSearch, searchScore } from "@/lib/search/match";
import { rankBySearch } from "@/lib/search/rank";

import type { Order } from "../domain/orders";

export type OrderFilter = "all" | "new" | "active" | "shipped" | "done";

export const ORDER_FILTERS: { key: OrderFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "new", label: "Новые" },
  { key: "active", label: "В работе" },
  { key: "shipped", label: "Отправлены" },
  { key: "done", label: "Завершены" },
];

export const matchesOrderFilter = (order: Order, filter: OrderFilter) => {
  if (filter === "all") return true;
  if (filter === "new") return order.status === "sent";
  if (filter === "active") return order.status === "processing" || order.status === "packed";
  if (filter === "shipped") return order.status === "shipped";
  return order.status === "delivered" || order.status === "cancelled";
};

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

export const matchesOrderQuery = (order: Order, query: string) => matchesSearch(query, orderSearchFields(order));

/** Свежие заказы выше; при поиске сильнее совпавшие поднимаются перед ними. */
export const sortOrderResults = (orders: Order[], query: string): Order[] =>
  rankBySearch(orders, query, orderSearchFields, (left, right) => right.createdAt - left.createdAt);

/** The KPI numbers and the per-tab counters. */
export const orderStats = (orders: Order[]) => ({
  new: orders.filter((order) => order.status === "sent").length,
  active: orders.filter((order) => order.status === "processing" || order.status === "packed").length,
  shipped: orders.filter((order) => order.status === "shipped").length,
  done: orders.filter((order) => order.status === "delivered" || order.status === "cancelled").length,
});
