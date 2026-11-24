import { useQuery } from "@tanstack/react-query";

import { STORE_ORDER_STATUS_LABELS } from "@/features/store-orders/domain/order";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { DashboardPeriod, EcosystemReport, RecentFlow, StatusRow } from "./ecosystem-types";

type Raw = components["schemas"]["EcosystemDashboardOut"];

export const ecosystemKey = (period: DashboardPeriod) => ["analytics", "ecosystem", period] as const;

/** The operator's combined view of both homes, from the EU projection. */
export function useEcosystemReport(period: DashboardPeriod) {
  return useQuery({
    queryKey: ecosystemKey(period),
    queryFn: async () => reportOf(await read(period), period),
    refetchOnWindowFocus: true,
  });
}

async function read(period: DashboardPeriod): Promise<Raw> {
  return dataOf(apiClient.GET("/v1/analytics/ecosystem", { params: { query: { period } } }));
}

export function reportOf(raw: Raw, period: DashboardPeriod): EcosystemReport {
  return {
    period,
    since: raw.since ?? null,
    stores: {
      total: raw.stores.total,
      active: raw.stores.active,
      paused: raw.stores.paused,
      pending: raw.stores.pending,
      newInPeriod: raw.stores.new_in_period,
    },
    suppliers: { total: raw.suppliers.total, verified: raw.suppliers.verified },
    orders: {
      count: raw.orders.count,
      units: raw.orders.units,
      amount: Number(raw.orders.amount),
      statuses: raw.orders.statuses.map(statusOf),
      recent: raw.orders.recent.map(flowOf),
    },
    catalog: {
      products: raw.catalog.products,
      inStock: raw.catalog.in_stock,
      outOfStock: raw.catalog.out_of_stock,
      noStockData: raw.catalog.no_stock,
      suppliers: raw.catalog.suppliers,
      averagePrice: Number(raw.catalog.average_price),
      categories: raw.catalog.categories.map((row) => ({ key: row.key, count: row.count })),
    },
    topStores: raw.top_stores.map((row) => ({
      id: row.id,
      name: row.name,
      city: row.city,
      plan: row.plan ?? null,
      status: row.status,
      orders: row.orders,
      revenue: Number(row.revenue),
    })),
    topSuppliers: raw.top_suppliers.map((row) => ({
      id: row.id,
      name: row.name,
      city: row.city,
      rating: row.rating,
      deliveryDays: row.delivery_days,
      products: row.products,
      orders: row.orders,
      amount: Number(row.amount),
    })),
    attention: {
      newIncoming: raw.attention.new_incoming,
      drafts: raw.attention.drafts,
      inTransit: raw.attention.in_transit,
      outOfStock: raw.attention.out_of_stock,
      pausedStores: raw.attention.paused_stores,
    },
    recent: raw.recent.map(flowOf),
  };
}

function statusOf(row: Raw["orders"]["statuses"][number]): StatusRow {
  return {
    key: row.key,
    label: STORE_ORDER_STATUS_LABELS[row.key as keyof typeof STORE_ORDER_STATUS_LABELS] ?? row.key,
    count: row.count,
    amount: Number(row.amount),
  };
}

function flowOf(row: {
  id: string;
  number: string;
  store: string;
  supplier: string;
  amount: string;
  status: string;
  created_at: string;
}): RecentFlow {
  return {
    id: row.id,
    number: row.number,
    store: row.store,
    supplier: row.supplier,
    amount: Number(row.amount),
    status: STORE_ORDER_STATUS_LABELS[row.status as keyof typeof STORE_ORDER_STATUS_LABELS] ?? row.status,
    createdAt: Date.parse(row.created_at),
  };
}
