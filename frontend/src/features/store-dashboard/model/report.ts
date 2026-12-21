import { useQuery } from "@tanstack/react-query";

import type { StoreOrderStatus } from "@/features/store-orders/domain/order";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { liveDomains } from "@/lib/api/query-domains";

export type StorePeriod = "1" | "7" | "30" | "365" | "all";

export interface RecentPurchase {
  id: string;
  number: string;
  supplier: string;
  amount: number;
  status: StoreOrderStatus;
  createdAt: number;
}

export interface DashboardReport {
  points: { label: string; amount: number }[];
  revenuePoints: { label: string; amount: number }[];
  profitPoints: { label: string; amount: number }[];
  spend: number;
  previousSpend: number;
  spendDelta: number;
  revenue: number;
  revenueDelta: number | null;
  profit: number;
  profitDelta: number | null;
  sales: number;
  salesDelta: number | null;
  purchasedUnits: number;
  activeProducts: number;
  pendingPositions: number;
  activeOrders: number;
  shippedOrders: number;
  draftOrders: number;
  suppliers: number;
  averageOrder: number;
  outOfStock: number;
  topSuppliers: { name: string; amount: number; orders: number }[];
  topProducts: { key: string; name: string; sku: string | null; quantity: number; amount: number }[];
  topBrands: { key: string; amount: number }[];
  categories: { key: string; count: number }[];
  recent: RecentPurchase[];
}

type Raw = components["schemas"]["StoreDashboardOut"];

const STORE = { "X-Portal-Role": "store" } as const;
const SHORT_DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
const MONTH = new Intl.DateTimeFormat("ru-RU", { month: "short" });

export const storeDashboardKey = (period: StorePeriod) => ["analytics", "store", period] as const;

/** The shop's dashboard from the server's projected days; one query per period. */
export function useStoreDashboard(period: StorePeriod) {
  return useQuery({
    queryKey: storeDashboardKey(period),
    queryFn: async () => reportOf(await read(period), period),
    meta: liveDomains("analytics", "orders", "sales", "inventory"),
  });
}

async function read(period: StorePeriod): Promise<Raw> {
  return dataOf(
    apiClient.GET("/v1/analytics/store", {
      headers: STORE,
      params: { query: { period } },
    }),
  );
}

export function reportOf(raw: Raw, period: StorePeriod): DashboardReport {
  const formatter = period === "all" ? MONTH : SHORT_DATE;
  return {
    points: raw.points.map((point) => ({
      label: formatter.format(new Date(`${point.day}T00:00:00`)),
      amount: Number(point.amount),
    })),
    revenuePoints: raw.revenue_points.map((point) => ({
      label: formatter.format(new Date(`${point.day}T00:00:00`)),
      amount: Number(point.amount),
    })),
    profitPoints: raw.profit_points.map((point) => ({
      label: formatter.format(new Date(`${point.day}T00:00:00`)),
      amount: Number(point.amount),
    })),
    spend: Number(raw.total),
    previousSpend: Number(raw.previous),
    spendDelta: raw.delta ?? 0,
    revenue: Number(raw.revenue),
    revenueDelta: raw.revenue_delta,
    profit: Number(raw.profit),
    profitDelta: raw.profit_delta,
    sales: raw.sales,
    salesDelta: raw.sales_delta,
    purchasedUnits: raw.purchased_units,
    activeProducts: raw.active_products,
    pendingPositions: raw.pending_positions,
    activeOrders: raw.active_orders,
    shippedOrders: raw.shipped_orders,
    draftOrders: raw.draft_orders,
    suppliers: raw.suppliers,
    averageOrder: Number(raw.average_order),
    outOfStock: raw.out_of_stock,
    topSuppliers: raw.top_suppliers.map((row) => ({
      name: row.name,
      amount: Number(row.amount),
      orders: row.orders,
    })),
    topProducts: raw.top_products.map((row) => ({
      key: row.key,
      name: row.name,
      sku: row.sku ?? null,
      quantity: row.quantity,
      amount: Number(row.amount),
    })),
    topBrands: raw.top_brands.map((row) => ({ key: row.key, amount: Number(row.amount) })),
    categories: raw.categories.map((row) => ({ key: row.key, count: row.count })),
    recent: raw.recent.map((row) => ({
      id: row.id,
      number: row.number,
      supplier: row.supplier,
      amount: Number(row.amount),
      status: row.status as StoreOrderStatus,
      createdAt: Date.parse(row.created_at),
    })),
  };
}
