import type { LeoFacts, SupplierRow, StoreRow } from "./ecosystem-types";

/** Raw nested rows from `/v1/admin/analytics/ecosystem`, shaped for the dashboard. */
export type RawLeo = {
  requests: number;
  failed: number;
  active_users: number;
  cost_usd: string;
  cost_rub: string | null;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  audio_tokens: number;
  image_tokens: number;
};

export type RawSupplier = {
  id: string;
  name: string;
  city: string;
  status: string;
  verified: boolean;
  rating: number;
  orders: number;
  units: number;
  gmv: string;
  margin: string;
  margin_percent: number | null;
  stores: number;
  cancelled: number;
  cancelled_amount: string;
  products: number;
  in_stock: number;
  last_order: string | null;
  last_import: string | null;
};

export type RawStore = {
  id: string;
  name: string;
  city: string;
  status: string;
  orders: number;
  purchases: string;
  units: number;
  average_order: string;
  revenue: string;
  profit: string;
  margin: string;
  margin_percent: number | null;
  sales: number;
  average_sale: string;
  refunds: number;
  refund_amount: string;
  active_products: number;
  last_order: string | null;
  last_sale: string | null;
};

export function leoOf(raw: RawLeo): LeoFacts {
  return {
    requests: raw.requests,
    failed: raw.failed,
    activeUsers: raw.active_users,
    costUsd: Number(raw.cost_usd),
    costRub: raw.cost_rub === null ? null : Number(raw.cost_rub),
    inputTokens: raw.input_tokens,
    outputTokens: raw.output_tokens,
    cachedTokens: raw.cached_tokens,
    audioTokens: raw.audio_tokens,
    imageTokens: raw.image_tokens,
  };
}

export function supplierOf(row: RawSupplier): SupplierRow {
  return {
    id: row.id,
    name: row.name,
    city: row.city,
    status: row.status,
    verified: row.verified,
    rating: row.rating,
    orders: row.orders,
    units: row.units,
    gmv: Number(row.gmv),
    margin: Number(row.margin),
    marginPercent: row.margin_percent,
    stores: row.stores,
    cancelled: row.cancelled,
    cancelledAmount: Number(row.cancelled_amount),
    products: row.products,
    inStock: row.in_stock,
    lastOrder: row.last_order,
    lastImport: row.last_import,
  };
}

export function storeOf(row: RawStore): StoreRow {
  return {
    id: row.id,
    name: row.name,
    city: row.city,
    status: row.status,
    orders: row.orders,
    purchases: Number(row.purchases),
    units: row.units,
    averageOrder: Number(row.average_order),
    revenue: Number(row.revenue),
    profit: Number(row.profit),
    margin: Number(row.margin),
    marginPercent: row.margin_percent,
    sales: row.sales,
    averageSale: Number(row.average_sale),
    refunds: row.refunds,
    refundAmount: Number(row.refund_amount),
    activeProducts: row.active_products,
    lastOrder: row.last_order,
    lastSale: row.last_sale,
  };
}
