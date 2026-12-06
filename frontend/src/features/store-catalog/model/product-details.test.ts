import { describe, expect, it } from "vitest";

import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";

import { productDetailsOf } from "./product-details";
import type { StoreProductRow } from "./products";

function offer(id: string, supplierId: string, supplierName: string, price: number, country: string): CatalogOffer {
  return {
    id,
    priceListId: `list-${supplierId}`,
    supplierId,
    supplierName,
    country,
    categoryEmoji: null,
    price,
    stock: 2,
    sku: `SKU-${id}`,
    uploadedAt: "2026-12-06T10:00:00Z",
  };
}

function row(product: CatalogProduct, best: CatalogOffer): StoreProductRow {
  return {
    rowKey: `${product.key}:${best.id}`,
    productId: product.key,
    product,
    best,
    price: best.price,
    salePrice: best.price,
    stock: best.stock,
    supplierCount: 2,
    offersCount: product.offers.length,
    offerSpread: 0,
  };
}

describe("productDetailsOf", () => {
  it("collects every supplier's offers, deduplicates them and keeps the clicked one", () => {
    const first = offer("one", "s1", "Поставщик 1", 1000, "IN");
    const second = offer("two", "s2", "Поставщик 2", 800, "AE");
    const third = offer("three", "s2", "Поставщик 2", 1200, "HK");
    const product: CatalogProduct = {
      key: "p-1",
      name: "iPhone",
      brand: "Apple",
      category: "phones",
      offers: [first, second, third],
      best: first,
      updatedAt: "2026-12-06T10:00:00Z",
    };
    const details = productDetailsOf(
      [row(product, first), row(product, second), row(product, { ...third, price: 500 })],
      row(product, first),
    );

    expect(details.offerCount).toBe(3);
    expect(details.supplierCount).toBe(2);
    expect(details.offers.map((item) => item.id)).toEqual(["two", "one", "three"]);
    expect(details.suppliers.map((item) => [item.name, item.offers])).toEqual([
      ["Поставщик 1", 1],
      ["Поставщик 2", 2],
    ]);
    expect(details.minPrice).toBe(800);
    expect(details.maxPrice).toBe(1200);
    expect(details.spread).toBe(400);
  });
});
