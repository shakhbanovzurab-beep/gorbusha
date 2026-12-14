import { describe, expect, it } from "vitest";

import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";

import { overlapsOf, visibleOverlaps } from "./overlaps";
import type { StoreProductRow } from "./products";

function row(name: string, sameness: string, supplier: string, price: number, country = "IN"): StoreProductRow {
  const best: CatalogOffer = {
    id: `${supplier}-${price}`,
    priceListId: "list",
    supplierId: supplier,
    supplierName: `Поставщик ${supplier}`,
    country,
    categoryEmoji: null,
    price,
    stock: 1,
    sku: null,
    uploadedAt: "2026-12-12T10:00:00Z",
  };
  const product: CatalogProduct = {
    key: name,
    sameness,
    name,
    brand: "Apple",
    category: "phones",
    offers: [best],
    best,
    updatedAt: "2026-12-12T10:00:00Z",
  };
  return {
    rowKey: best.id,
    productId: name,
    product,
    best,
    price,
    salePrice: price,
    stock: 1,
    supplierCount: 1,
    offersCount: 1,
    offerSpread: 0,
  };
}

describe("overlapsOf", () => {
  const black = "apple|16 iphone|128gb||black";
  const rows = [
    row("iPhone 16 128GB Black", black, "a", 70000),
    row("Apple iPhone 16 128Gb Черный", black, "b", 68000),
    row("iPhone 16 128GB Black", black, "b", 69000),
    row("iPhone 16 128GB Black", black, "c", 66000, "AE"),
    row("iPhone 16 128GB White", "apple|16 iphone|128gb||white", "c", 65000),
  ];

  it("groups only identical products of one country, a supplier's best price once", () => {
    const overlaps = overlapsOf(rows);
    expect(overlaps).toHaveLength(1);
    const [overlap] = overlaps;
    expect(overlap?.offers.map((offer) => [offer.supplierId, offer.price])).toEqual([
      ["b", 68000],
      ["a", 70000],
    ]);
    expect([overlap?.min, overlap?.max, overlap?.spread]).toEqual([68000, 70000, 2000]);
  });

  it("finds by words and sorts by saving", () => {
    expect(visibleOverlaps(overlapsOf(rows), "черный", "saving")).toHaveLength(1);
    expect(visibleOverlaps(overlapsOf(rows), "white", "saving")).toHaveLength(0);
  });
});
