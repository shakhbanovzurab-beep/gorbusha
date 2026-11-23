import { describe, expect, it } from "vitest";

import { reportOf } from "./report";

const RAW = {
  period: "30",
  points: [{ day: "2026-11-01", amount: "1200.00" }],
  total: "1200.00",
  previous: "600.00",
  delta: 100,
  active_orders: 1,
  shipped_orders: 0,
  draft_orders: 0,
  suppliers: 1,
  average_order: "1200.00",
  out_of_stock: 0,
  top_suppliers: [{ id: "supplier", name: "Поставщик", orders: 1, amount: "1200.00" }],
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
  });
});
