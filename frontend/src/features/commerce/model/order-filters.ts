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

export const matchesOrderQuery = (order: Order, query: string) => {
  const term = query.trim().toLowerCase();
  if (!term) return true;
  const haystack = [
    order.number,
    order.storeName,
    order.city,
    order.contact,
    ...order.items.map((item) => `${item.name} ${item.sku}`),
  ]
    .join(" ")
    .toLowerCase();
  return haystack.includes(term);
};

/** The KPI numbers and the per-tab counters. */
export const orderStats = (orders: Order[]) => ({
  new: orders.filter((order) => order.status === "sent").length,
  active: orders.filter((order) => order.status === "processing" || order.status === "packed").length,
  shipped: orders.filter((order) => order.status === "shipped").length,
  done: orders.filter((order) => order.status === "delivered" || order.status === "cancelled").length,
});
