import { describe, expect, it } from "vitest";

import { reportOf } from "./report";

const RAW = {
  period: "30",
  points: [{ day: "2026-11-01", amount: "1200.00" }],
  revenue_points: [{ day: "2026-11-01", amount: "3400.00" }],
  profit_points: [{ day: "2026-11-01", amount: "640.00" }],
  total: "1200.00",
  previous: "600.00",
  delta: 100,
  revenue: "3400.00",
  revenue_delta: 11.4,
  profit: "640.00",
  profit_delta: 9.2,
  sales: 3,
  sales_delta: 7.8,
  purchased_units: 12,
  active_products: 428,
  pending_positions: 12,
  active_orders: 1,
  shipped_orders: 0,
  draft_orders: 0,
  suppliers: 1,
  average_order: "1200.00",
  out_of_stock: 0,
  top_suppliers: [{ id: "supplier", name: "Поставщик", orders: 1, amount: "1200.00" }],
  top_products: [{ key: "phone", name: "Phone", sku: "A-1", quantity: 2, amount: "2400.00" }],
  top_brands: [{ key: "Acme", amount: "2400.00" }],
  categories: [{ key: "phones", count: 2 }],
  recent: [
    {
      id: "order",
      number: "ЗК-1",
      supplier: "Поставщик",
      amount: "1200.00",
      status: "sent",
      created_at: "2026-11-01T10:00:00+03:00",
    },
  ],
  attention: { drafts: 0, shipped: 0, out_of_stock: 0 },
} as Parameters<typeof reportOf>[0];

describe("the store dashboard", () => {
  it("keeps the spend, the supplier list and the newest order", () => {
    const report = reportOf(RAW, "30");
    expect(report.spend).toBe(1200);
    expect(report.spendDelta).toBe(100);
    expect(report.topSuppliers[0]?.name).toBe("Поставщик");
    expect(report.recent[0]?.status).toBe("sent");
    expect(report.recent[0]?.createdAt).toBe(Date.parse("2026-11-01T10:00:00+03:00"));
    expect(report.revenue).toBe(3400);
    expect(report.profit).toBe(640);
    expect(report.sales).toBe(3);
    expect(report.purchasedUnits).toBe(12);
    expect(report.topProducts[0]?.name).toBe("Phone");
    expect(report.topBrands[0]?.key).toBe("Acme");
  });
});
