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

function product(key: string, sameness: string, offers: CatalogOffer[]): CatalogProduct {
  return {
    key,
    sameness,
    name: key,
    brand: "Apple",
    category: "phones",
    offers,
    best: offers[0] as CatalogOffer,
    updatedAt: "2026-12-06T10:00:00Z",
  };
}

describe("productDetailsOf", () => {
  it("collects only identical products of the same country, from every supplier", () => {
    const mine = offer("one", "s1", "Поставщик 1", 1000, "IN");
    const twin = offer("two", "s2", "Поставщик 2", 800, "IN");
    const otherCountry = offer("three", "s2", "Поставщик 2", 700, "AE");
    const otherColour = offer("four", "s3", "Поставщик 3", 600, "IN");
    const iphone = "apple|16 iphone|128gb||black";
    const first = product("iPhone 16 128GB Black", iphone, [mine]);
    const second = product("Apple iPhone 16 128Gb Черный", iphone, [twin, otherCountry]);
    const white = product("iPhone 16 128GB White", "apple|16 iphone|128gb||white", [otherColour]);
    const details = productDetailsOf(
      [row(first, mine), row(second, twin), row(second, otherCountry), row(white, otherColour)],
      row(first, mine),
    );

    expect(details.offers.map((item) => item.id)).toEqual(["two", "one"]);
    expect(details.suppliers.map((item) => [item.name, item.offers])).toEqual([
      ["Поставщик 1", 1],
      ["Поставщик 2", 1],
    ]);
    expect([details.minPrice, details.maxPrice, details.spread]).toEqual([800, 1000, 200]);
  });
});
