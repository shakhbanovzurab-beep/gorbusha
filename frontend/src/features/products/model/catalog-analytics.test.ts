import { describe, expect, it } from "vitest";

import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { catalogAnalytics, modelOf } from "./catalog-analytics";

const offer = (id: string, price: number, supplierName: string): CatalogOffer => ({
  id,
  priceListId: `list-${id}`,
  supplierId: `supplier-${supplierName}`,
  supplierName,
  country: "IN",
  categoryEmoji: null,
  price,
  stock: 5,
  sku: null,
  uploadedAt: "2026-11-24T00:00:00.000Z",
});

const row = (name: string, prices: number[], supplierNames: string[], marginPercent = 20): CatalogRow => {
  const offers = prices.map((price, index) => offer(`${name}-${index}`, price, supplierNames[index]));
  const best = offers.reduce((left, right) => (right.price < left.price ? right : left));
  const purchase = best.price;
  const sale = Math.round(purchase * (1 + marginPercent / 100));
  return {
    product: {
      key: name,
      name,
      brand: "Apple",
      category: "phones",
      offers,
      best,
      updatedAt: "2026-11-24T00:00:00.000Z",
    },
    markup: { kind: "percent", value: marginPercent, source: "none" },
    purchase,
    sale,
    margin: sale - purchase,
    marginPercent,
    markupPercent: marginPercent,
    stock: 5,
    offersCount: offers.length,
  };
};

describe("catalogAnalytics", () => {
  it("counts the catalogue, its offers and price lists", () => {
    const data = catalogAnalytics([row("iPhone 15", [100, 120], ["аква", "форма"]), row("iPhone 16", [200], ["аква"])]);

    expect(data.kpi).toMatchObject({ products: 2, offers: 3, priceLists: 3, inStock: 2, averageMargin: 20 });
  });

  it("sums the spread over every product, but lists only the widest eight", () => {
    const rows = [
      ...Array.from({ length: 10 }, (_, index) => row(`Телефон ${index}`, [100, 200], ["аква", "форма"])),
      row("Один прайс", [300], ["аква"]),
    ];

    const data = catalogAnalytics(rows);

    expect(data.kpi.savings).toBe(1000);
    expect(data.opportunities).toHaveLength(8);
    expect(data.opportunities.every((item) => item.spread === 100)).toBe(true);
  });

  it("keeps stock slices only for the states that have products", () => {
    const inStock = row("В наличии", [100], ["аква"]);
    const unknown = { ...row("Без остатка", [200], ["аква"]), stock: null };

    const data = catalogAnalytics([inStock, unknown]);

    expect(data.stock).toEqual([
      { name: "В наличии", value: 1 },
      { name: "Не указан", value: 1 },
    ]);
  });

  it("uses the owner's category names", () => {
    const data = catalogAnalytics([row("iPhone 15", [100], ["аква"])]);

    expect(data.categories[0]).toMatchObject({ name: "Смартфоны", products: 1 });
  });

  it("returns empty series for an empty catalogue", () => {
    const data = catalogAnalytics([]);

    expect(data.kpi).toMatchObject({ products: 0, offers: 0, priceLists: 0, savings: 0, averageMargin: 0 });
    expect(data.opportunities).toEqual([]);
    expect(data.stock).toEqual([]);
    expect(data.scatter).toEqual([]);
  });
});

describe("the server summary", () => {
  it("replaces the row-derived totals with the full-offer aggregates", () => {
    const data = catalogAnalytics([row("iPhone 15", [100], ["аква"])], {
      products: 1,
      offers: 7,
      suppliers: 3,
      inStock: 1,
      averageMargin: 12.5,
      savings: 4200,
      suppliersTop: [{ name: "аква", wins: 1, offers: 5 }],
      countriesTop: [{ code: "IN", wins: 1, offers: 4 }],
      opportunities: [{ name: "iPhone 15", best: 100, highest: 130, spread: 30, margin: 12.5 }],
    });

    expect(data.kpi).toMatchObject({ offers: 7, priceLists: 1, averageMargin: 12.5, savings: 4200 });
    expect(data.priceLists[0]).toMatchObject({ wins: 1, offers: 1 });
    expect(data.priceLists[0]?.name).toContain("Прайс-лист от");
    expect(data.countries).toEqual([{ code: "IN", name: "Индия", wins: 1, offers: 4 }]);
    expect(data.opportunities[0].spread).toBe(30);
  });
});

describe("modelOf", () => {
  it("keeps the model and drops storage, colour and part numbers", () => {
    expect(modelOf("iPhone 17 Pro 256Gb Orange")).toBe("iPhone 17 Pro");
    expect(modelOf("Galaxy S24 Ultra 512GB Titanium Gray")).toBe("Galaxy S24 Ultra");
    expect(modelOf("AirPods 4")).toBe("AirPods 4");
    expect(modelOf("Apple Watch SE 3 40 Midnight 2025 S/M MEH94")).toBe("Apple Watch SE 3 40");
  });
});
