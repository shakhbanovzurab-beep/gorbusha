import { describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ listProducts: vi.fn() }));

vi.mock("@/features/store-inventory/api/products-api", () => api);

import { bestHits } from "./helpers";
import { storeInventorySource } from "./inventory-source";

describe("store inventory search source", () => {
  it("finds assortment rows and opens my-products with the query", async () => {
    api.listProducts.mockResolvedValue({
      items: [
        {
          id: null,
          product_id: "p-1",
          sku: "IPAD-PRO-256",
          name: "iPad Pro 11 M5 256Gb Space Black",
          supplier_name: "ТехноМир",
          category: "Планшеты",
          memory: "256Gb",
          color: "Space Black",
          country: "CN",
          purchase_price: "1000",
          retail_price: "1200",
          purchased: 1,
          sold: 0,
          stock_adjustment: 0,
          stock: 2,
          source: "purchase",
          updated_at: "2026-11-01T10:00:00Z",
        },
      ],
      next_cursor: null,
      totals: { count: 1, units: 2, purchase_value: "2000", retail_value: "2400" },
      total_count: 1,
    });

    const source = storeInventorySource();
    const hits = await source.search("айпад про");
    const best = bestHits(hits, "айпад про");

    expect(api.listProducts).toHaveBeenCalledWith({ query: "айпад про", stock: "all", limit: 100 });
    expect(best[0]).toMatchObject({
      source: "inventory",
      title: "iPad Pro 11 M5 256Gb Space Black",
      href: "/store/my-products?q=iPad%20Pro%2011%20M5%20256Gb%20Space%20Black",
      family: "ipad pro",
      at: "2026-11-01T10:00:00Z",
    });
    expect(best[0]?.snippet).toContain("IPAD-PRO-256");
  });
});
