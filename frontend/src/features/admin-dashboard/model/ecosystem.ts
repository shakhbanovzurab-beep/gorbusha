import { useQuery } from "@tanstack/react-query";

import { STORE_ORDER_STATUS_LABELS } from "@/features/store-orders/domain/order";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { liveDomains } from "@/lib/api/query-domains";

import { leoOf, storeOf, supplierOf } from "./ecosystem-rows";
import type { DashboardPeriod, EcosystemReport, RecentFlow, StatusRow } from "./ecosystem-types";

type Raw = components["schemas"]["EcosystemDashboardOut"];

export const ecosystemKey = (period: DashboardPeriod) => ["analytics", "ecosystem", period] as const;

/** The operator's combined view of the platform, from its daily projection. */
export function useEcosystemReport(period: DashboardPeriod) {
  return useQuery({
    queryKey: ecosystemKey(period),
    queryFn: async () => reportOf(await read(period), period),
    refetchOnWindowFocus: true,
    meta: liveDomains("analytics", "admin-users"),
  });
}

async function read(period: DashboardPeriod): Promise<Raw> {
  return dataOf(apiClient.GET("/v1/admin/analytics/ecosystem", { params: { query: { period } } }));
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
    finance: {
      gmv: Number(raw.finance.gmv),
      orders: raw.finance.orders,
      units: raw.finance.units,
      averageOrder: Number(raw.finance.average_order),
      revenue: Number(raw.finance.revenue),
      profit: Number(raw.finance.profit),
      margin: Number(raw.finance.margin),
      marginPercent: raw.finance.margin_percent,
      sales: raw.finance.sales,
      averageSale: Number(raw.finance.average_sale),
      refunds: raw.finance.refunds,
      refundAmount: Number(raw.finance.refund_amount),
      cancelled: raw.finance.cancelled,
      cancelledAmount: Number(raw.finance.cancelled_amount),
      cancelledShare: raw.finance.cancelled_share,
      activeStores: raw.finance.active_stores,
      activeSuppliers: raw.finance.active_suppliers,
      usersTotal: raw.finance.users_total,
      usersNew: raw.finance.users_new,
      usersActive: raw.finance.users_active,
    },
    previous: {
      gmv: Number(raw.previous.gmv),
      orders: raw.previous.orders,
      revenue: Number(raw.previous.revenue),
      sales: raw.previous.sales,
    },
    leo: leoOf(raw.leo),
    storage: {
      usedBytes: raw.storage.used_bytes,
      files: raw.storage.files,
      limitBytes: raw.storage.limit_bytes,
      over80: raw.storage.over_80,
      over90: raw.storage.over_90,
      over100: raw.storage.over_100,
    },
    supplierRows: raw.supplier_rows.map(supplierOf),
    storeRows: raw.store_rows.map(storeOf),
    series: raw.series.map((row) => ({
      day: row.day,
      orders: row.orders,
      gmv: Number(row.gmv),
      revenue: Number(row.revenue),
      sales: row.sales,
      leoCostUsd: Number(row.leo_cost_usd),
      storageUsed: row.storage_used,
    })),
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

function flowOf(row: Raw["orders"]["recent"][number]): RecentFlow {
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
