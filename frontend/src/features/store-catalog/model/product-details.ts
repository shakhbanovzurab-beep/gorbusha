import type { CatalogOffer } from "@/features/prices/domain/catalog";

import type { StoreProductRow } from "./products";

export interface ProductSupplierSummary {
  id: string;
  name: string;
  offers: number;
  minPrice: number;
}

export interface ProductDetails {
  offers: CatalogOffer[];
  suppliers: ProductSupplierSummary[];
  minPrice: number;
  maxPrice: number;
  spread: number;
  offerCount: number;
  supplierCount: number;
}

/** Ключ идентичного товара: те же модель, память, ОЗУ и цвет, а страна — та же, что у предложения. */
export function samenessOf(row: StoreProductRow): string {
  return `${row.product.sameness ?? row.product.key}|${row.best.country ?? "none"}`;
}

/**
 * Every offer of the identical product across the market rows loaded: same model, memory, RAM, colour
 * and country (ADR 0097), with the suppliers behind them. The clicked row's offer is always present.
 */
export function productDetailsOf(rows: readonly StoreProductRow[], current: StoreProductRow): ProductDetails {
  const offers = new Map<string, CatalogOffer>();
  const wanted = samenessOf(current);
  for (const row of rows) {
    if (samenessOf(row) === wanted) offers.set(row.best.id, row.best);
  }
  offers.set(current.best.id, current.best);

  const ordered = [...offers.values()].toSorted(
    (left, right) =>
      left.price - right.price || (left.supplierName ?? "").localeCompare(right.supplierName ?? "", "ru"),
  );
  const suppliers = new Map<string, ProductSupplierSummary>();
  for (const offer of ordered) {
    const summary = suppliers.get(offer.supplierId) ?? {
      id: offer.supplierId,
      name: offer.supplierName,
      offers: 0,
      minPrice: offer.price,
    };
    summary.offers += 1;
    summary.minPrice = Math.min(summary.minPrice, offer.price);
    suppliers.set(offer.supplierId, summary);
  }

  const prices = ordered.map((offer) => offer.price);
  return {
    offers: ordered,
    suppliers: [...suppliers.values()].toSorted((left, right) => left.name.localeCompare(right.name, "ru")),
    minPrice: prices[0] ?? 0,
    maxPrice: prices.at(-1) ?? 0,
    spread: (prices.at(-1) ?? 0) - (prices[0] ?? 0),
    offerCount: ordered.length,
    supplierCount: suppliers.size,
  };
}
