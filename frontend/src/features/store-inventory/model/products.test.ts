import { describe, expect, it } from "vitest";

import type { ProductOut } from "../api/products-api";
import { productKey, type StoreProduct, unitMargin } from "../domain/product";
import { productOf } from "./products";

const row = (overrides: Partial<ProductOut> = {}): ProductOut => ({
  id: "6f7e8d9c-1a2b-4c3d-8e9f-0a1b2c3d4e5f",
  product_id: null,
  sku: "B-2",
  name: "Case",
  supplier_name: "Склад",
  category: "cases",
  memory: "128 ГБ",
  color: "Чёрный",
  country: "Китай",
  purchase_price: "100.00",
  retail_price: "300.00",
  purchased: 0,
  sold: 1,
  stock_adjustment: 5,
  stock: 4,
  source: "manual",
  updated_at: "2026-11-30T10:00:00Z",
  ...overrides,
});

const product = (overrides: Partial<StoreProduct> = {}): StoreProduct => ({
  ...productOf(row()),
  ...overrides,
});

describe("store inventory", () => {
  it("maps the API row to the shop product", () => {
    const mapped = productOf(row());

    expect(mapped.sku).toBe("B-2");
    expect(mapped.category).toBe("cases");
    expect(mapped.memory).toBe("128 ГБ");
    expect(mapped.purchasePrice).toBe(100);
    expect(mapped.retailPrice).toBe(300);
    expect(mapped.updatedAt).toBe(Date.parse("2026-11-30T10:00:00Z"));
  });

  it("keys a bought product by the catalogue product and a manual one by its row", () => {
    expect(productKey(product({ productId: "product-1" }))).toBe("product-1");
    expect(productKey(product())).toBe("6f7e8d9c-1a2b-4c3d-8e9f-0a1b2c3d4e5f");
  });

  it("computes the unit margin only when a retail price is set", () => {
    expect(unitMargin(product())).toBe(200);
    expect(unitMargin(product({ retailPrice: null }))).toBeNull();
  });
});
