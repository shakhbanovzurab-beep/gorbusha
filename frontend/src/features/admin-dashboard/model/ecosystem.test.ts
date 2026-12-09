import { describe, expect, it } from "vitest";

import { reportOf } from "./ecosystem";

const FLOW = {
  id: "order",
  number: "ЗК-1",
  store: "Магазин",
  supplier: "Поставщик",
  amount: "1200.00",
  status: "sent",
  created_at: "2026-11-01T10:00:00+03:00",
};

const RAW = {
  period: "30d",
  since: "2026-11-01",
  stores: { total: 1, active: 1, paused: 0, pending: 0, new_in_period: 1 },
  suppliers: { total: 2, verified: 1 },
  orders: {
    count: 1,
    units: 2,
    amount: "1200.00",
    statuses: [{ key: "sent", count: 1, amount: "1200.00" }],
    recent: [FLOW],
  },
  catalog: {
    products: 2,
    in_stock: 1,
    out_of_stock: 1,
    no_stock: 0,
    suppliers: 2,
    average_price: "1200.00",
    categories: [{ key: "phones", count: 2 }],
  },
  top_stores: [
    {
      id: "store",
      name: "Магазин",
      city: "Москва",
      plan: null,
      status: "active",
      orders: 1,
      revenue: "1200.00",
    },
  ],
  top_suppliers: [
    {
      id: "supplier",
      name: "Поставщик",
      city: "Москва",
      rating: 4.5,
      products: 2,
      orders: 1,
      amount: "1200.00",
    },
  ],
  attention: { new_incoming: 1, drafts: 0, in_transit: 0, out_of_stock: 1, paused_stores: 0 },
  recent: [FLOW],
  finance: {
    gmv: "1200.00",
    orders: 1,
    units: 2,
    average_order: "1200.00",
    revenue: "900.00",
    profit: "300.00",
    margin: "600.00",
    margin_percent: 33.33,
    sales: 1,
    average_sale: "900.00",
    refunds: 0,
    refund_amount: "0.00",
    cancelled: 0,
    cancelled_amount: "0.00",
    cancelled_share: 0,
    active_stores: 1,
    active_suppliers: 1,
    users_total: 3,
    users_new: 1,
    users_active: 2,
  },
  previous: { gmv: "600.00", orders: 1, revenue: "400.00", sales: 1 },
  leo: {
    requests: 2,
    failed: 0,
    active_users: 1,
    cost_usd: "0.10",
    cost_rub: "10.00",
    input_tokens: 100,
    output_tokens: 50,
    cached_tokens: 0,
    audio_tokens: 0,
    image_tokens: 0,
  },
  storage: {
    used_bytes: 1024,
    files: 1,
    limit_bytes: 53687091200,
    over_80: 0,
    over_90: 0,
    over_100: 0,
  },
  supplier_rows: [],
  store_rows: [],
  series: [],
} as Parameters<typeof reportOf>[0];

describe("the ecosystem dashboard", () => {
  it("has one order funnel and both sides' names in the newest flow", () => {
    const report = reportOf(RAW, "30d");
    expect(report.orders.count).toBe(1);
    expect(report.orders.amount).toBe(1200);
    expect(report.orders.statuses[0]?.label).toBe("Отправлен поставщику");
    expect(report.recent[0]?.store).toBe("Магазин");
    expect(report.recent[0]?.supplier).toBe("Поставщик");
    expect(report.catalog.noStockData).toBe(0);
  });
});
