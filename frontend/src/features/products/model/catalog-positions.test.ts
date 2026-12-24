import { expect, it } from "vitest";

import { EMPTY_FILTERS, filterRows, sortRows } from "@/features/prices/domain/catalog-view";
import type { components } from "@/lib/api/generated/schema";

import { catalogRowOf } from "./catalog-mappers";
import { positionId, positionsOf } from "./catalog-positions";
import { positionCount } from "./format";

type Row = components["schemas"]["CatalogBulkRowOut"];

const offer = (id: string, country: string, price: string, stock: number): Row["best_offer"] => ({
  id,
  price_list_id: `list-${country}`,
  vendor_id: "vendor",
  vendor: "Поставщик",
  country,
  category_emoji: null,
  place_key: `country:${country}`,
  price,
  stock,
  sku: `SKU-${id}`,
  uploaded_at: "2026-12-23T10:00:00Z",
});

const best = offer("a", "HK", "1000", 0);
const row: Row = {
  key: "Apple|iphone 15",
  name: "iPhone 15",
  brand: "Apple",
  storage: null,
  color: null,
  category: "phones",
  preferred_price_list_id: null,
  preferred_place: null,
  country_preferences: {},
  offers_count: 3,
  overlap_vendors: 1,
  best_offer: best,
  purchase: "1000",
  sale: "1100",
  margin: "100",
  margin_percent: "10",
  markup: { kind: "percent", value: "10", source: "all" },
  stock: 12,
  updated_at: "2026-12-23T10:00:00Z",
  offers: [best, offer("b", "JP", "1200", 5), offer("c", "IN", "1300", 7)],
};

const positions = positionsOf([catalogRowOf(row)]);
const idsOf = (rows: typeof positions) => rows.map(positionId);

it("lists every offer of a product as a position with its own price, stock and sale price", () => {
  expect(positions.map((item) => [positionId(item), item.purchase, item.stock, item.sale])).toEqual([
    ["a", 1000, 0, 1100],
    ["b", 1200, 5, 1350],
    ["c", 1300, 7, 1450],
  ]);
  expect(positions.map((item) => item.product.best.best)).toEqual([true, false, false]);
});

it("filters and sorts positions by their own values, not by the product's", () => {
  const found = (changes: Partial<typeof EMPTY_FILTERS>) =>
    idsOf(filterRows(positions, { ...EMPTY_FILTERS, ...changes }));
  expect(found({ stock: "in" })).toEqual(["b", "c"]);
  expect(found({ stock: "out" })).toEqual(["a"]);
  expect(found({ minPrice: 1250 })).toEqual(["c"]);
  expect(found({ priceListId: "list-JP" })).toEqual(["b"]);
  expect(found({ query: "SKU-c" })).toEqual(["c"]);
  expect(found({ minOffers: 3 })).toHaveLength(3);
  expect(idsOf(sortRows(positions, "price-desc"))).toEqual(["c", "b", "a"]);
});

it("falls back to the best offer of a read that names no others", () => {
  const { offers: _, ...page } = row;
  expect(idsOf(positionsOf([catalogRowOf(page)]))).toEqual(["a"]);
});

it("counts positions in words", () => {
  expect([1, 2, 1063].map(positionCount)).toEqual(["1 позиция", "2 позиции", "1\u00a0063 позиции"]);
});
