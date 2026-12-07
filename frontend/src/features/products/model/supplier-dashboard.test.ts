import { describe, expect, it } from "vitest";

import { dashboardOf } from "./supplier-dashboard";

const RAW = {
  period: "month",
  points: [{ day: "2026-11-01", amount: "1200.00" }],
  total: "1200.00",
  previous: "0.00",
  delta: null,
  average_per_day: "40.00",
  average_order: "1200.00",
  average_order_delta: 3.1,
  orders: 1,
  orders_delta: 8.5,
  buyers: 1,
  buyers_delta: 12.0,
  pending_orders: 1,
  active_products: 2,
  margin: "200.00",
  catalogue: { products: 2, out_of_stock: 0, fresh_at: null },
  statuses: [{ key: "sent", count: 1, amount: "1200.00" }],
  top_stores: [{ id: "store", name: "Магазин", orders: 1, amount: "1200.00" }],
  top_categories: [{ key: "phones", amount: "1200.00" }],
  top_products: [{ id: "product", name: "Phone", sku: "A-1", quantity: 1, amount: "1200.00" }],
  top_brands: [{ key: "Acme", amount: "1200.00" }],
  dimensions: null,
} as Parameters<typeof dashboardOf>[0];

describe("the supplier dashboard", () => {
  it("reads the contract's decimal strings as the chart's numbers", () => {
    const data = dashboardOf(RAW, "month");
    expect(data.report.total).toBe(1200);
    expect(data.report.points[0]?.amount).toBe(1200);
    expect(data.report.points[0]?.label).not.toBe("");
    expect(data.averageOrder).toBe(1200);
    expect(data.topCategories[0]?.label).toBe("Смартфоны");
    expect(data.topProducts[0]?.quantity).toBe(1);
    expect(data.topBrands[0]?.label).toBe("Acme");
    expect(data.pendingOrders).toBe(1);
  });
});
