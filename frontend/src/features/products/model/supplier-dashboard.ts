import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { liveDomains } from "@/lib/api/query-domains";

import { CATEGORY_LABELS } from "../model/category-labels";
import { pointLabel, type RevenuePeriod, type RevenueReport } from "./revenue";

type Raw = components["schemas"]["SupplierDashboardOut"];

export interface SupplierDashboard {
  report: RevenueReport;
  averagePerDay: number;
  orders: number;
  ordersDelta: number | null;
  averageOrder: number;
  averageOrderDelta: number | null;
  buyers: number;
  buyersDelta: number | null;
  pendingOrders: number;
  activeProducts: number;
  margin: number;
  catalogue: { products: number; outOfStock: number; freshAt: string | null };
  statuses: { key: string; count: number; amount: number }[];
  topStores: { key: string; label: string; amount: number; orders: number }[];
  topCategories: { key: string; label: string; amount: number }[];
  topProducts: { key: string; label: string; amount: number; quantity: number }[];
  topBrands: { key: string; label: string; amount: number }[];
}

const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

export const supplierDashboardKey = (period: RevenuePeriod) => ["analytics", "supplier", period] as const;

/** The supplier's period dashboard, once per period, from the server's projected days. */
export function useSupplierDashboard(period: RevenuePeriod) {
  return useQuery({
    queryKey: supplierDashboardKey(period),
    queryFn: async () => dashboardOf(await read(period), period),
    meta: liveDomains("analytics", "orders", "catalog"),
  });
}

async function read(period: RevenuePeriod): Promise<Raw> {
  return dataOf(
    apiClient.GET("/v1/analytics/dashboard", {
      headers: SUPPLIER,
      params: { query: { period } },
    }),
  );
}

export function dashboardOf(raw: Raw, period: RevenuePeriod): SupplierDashboard {
  return {
    report: {
      points: raw.points.map((point) => ({
        label: pointLabel(point.day, period),
        amount: Number(point.amount),
      })),
      total: Number(raw.total),
      previous: Number(raw.previous),
      delta: raw.delta,
    },
    averagePerDay: Number(raw.average_per_day),
    orders: raw.orders,
    ordersDelta: raw.orders_delta,
    averageOrder: Number(raw.average_order),
    averageOrderDelta: raw.average_order_delta,
    buyers: raw.buyers,
    buyersDelta: raw.buyers_delta,
    pendingOrders: raw.pending_orders,
    activeProducts: raw.active_products,
    margin: Number(raw.margin),
    catalogue: {
      products: raw.catalogue.products,
      outOfStock: raw.catalogue.out_of_stock,
      freshAt: raw.catalogue.fresh_at ?? null,
    },
    statuses: raw.statuses.map((row) => ({ key: row.key, count: row.count, amount: Number(row.amount) })),
    topStores: raw.top_stores.map((row) => ({
      key: row.id,
      label: row.name,
      amount: Number(row.amount),
      orders: row.orders,
    })),
    topCategories: raw.top_categories.map((row) => ({
      key: row.key,
      label: CATEGORY_LABELS[row.key as keyof typeof CATEGORY_LABELS] ?? row.key,
      amount: Number(row.amount),
    })),
    topProducts: raw.top_products.map((row) => ({
      key: row.id,
      label: row.name,
      amount: Number(row.amount),
      quantity: row.quantity,
    })),
    topBrands: raw.top_brands.map((row) => ({
      key: row.key,
      label: row.key,
      amount: Number(row.amount),
    })),
  };
}
