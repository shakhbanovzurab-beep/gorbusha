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
      delivery_days: 2,
      products: 2,
      orders: 1,
      amount: "1200.00",
    },
  ],
  attention: { new_incoming: 1, drafts: 0, in_transit: 0, out_of_stock: 1, paused_stores: 0 },
  recent: [FLOW],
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
