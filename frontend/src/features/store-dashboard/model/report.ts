import type { StoreProductRow } from "@/features/store-catalog/model/products";
import { itemSupplierName, type StoreOrder, storeOrderTotal } from "@/features/store-orders/domain/order";

import { previousSpendTotal, spendPoints } from "../data/spend-history";

export interface DashboardReport {
  points: { label: string; amount: number }[];
  spend: number;
  previousSpend: number;
  spendDelta: number;
  activeOrders: number;
  shippedOrders: number;
  draftOrders: number;
  suppliers: number;
  averageOrder: number;
  outOfStock: number;
  topSuppliers: { name: string; amount: number; orders: number }[];
  categories: { key: string; count: number }[];
  recent: StoreOrder[];
}

/** One pass over the shop's orders and the market rows for every number the dashboard shows. */
export function dashboardReport(orders: StoreOrder[], rows: StoreProductRow[]): DashboardReport {
  const points = spendPoints();
  const spend = points.reduce((sum, point) => sum + point.amount, 0);
  const previousSpend = previousSpendTotal(spend);
  const countable = orders.filter((order) => order.status !== "cancelled");
  const amountBySupplier = new Map<string, { amount: number; orders: number }>();
  for (const order of countable) {
    const perOrder = new Map<string, number>();
    for (const item of order.items) {
      const name = itemSupplierName(order, item);
      perOrder.set(name, (perOrder.get(name) ?? 0) + item.quantity * item.price);
    }
    for (const [name, amount] of perOrder) {
      const current = amountBySupplier.get(name) ?? { amount: 0, orders: 0 };
      amountBySupplier.set(name, { amount: current.amount + amount, orders: current.orders + 1 });
    }
  }
  const categories = new Map<string, number>();
  for (const row of rows) {
    categories.set(row.product.category, (categories.get(row.product.category) ?? 0) + 1);
  }
  const orderSuppliers = [...amountBySupplier.entries()]
    .map(([name, value]) => ({ name, ...value }))
    .sort((left, right) => right.amount - left.amount);
  const orderSpend = orderSuppliers.reduce((sum, supplier) => sum + supplier.amount, 0);

  return {
    points,
    spend,
    previousSpend,
    spendDelta: previousSpend > 0 ? ((spend - previousSpend) / previousSpend) * 100 : 0,
    activeOrders: orders.filter(
      (order) => order.status === "sent" || order.status === "processing" || order.status === "packed",
    ).length,
    shippedOrders: orders.filter((order) => order.status === "shipped").length,
    draftOrders: orders.filter((order) => order.status === "draft").length,
    suppliers: new Set(rows.flatMap((row) => row.product.offers.map((offer) => offer.supplierId))).size,
    averageOrder:
      countable.length > 0
        ? Math.round(countable.reduce((sum, order) => sum + storeOrderTotal(order), 0) / countable.length)
        : 0,
    outOfStock: rows.filter((row) => (row.stock ?? 0) <= 0).length,
    topSuppliers: orderSuppliers.slice(0, 4).map((supplier) => ({
      ...supplier,
      amount: orderSpend > 0 ? Math.round((supplier.amount / orderSpend) * spend) : 0,
    })),
    categories: [...categories.entries()]
      .map(([key, count]) => ({ key, count }))
      .sort((left, right) => right.count - left.count),
    recent: orders.toSorted((left, right) => right.createdAt - left.createdAt).slice(0, 5),
  };
}
