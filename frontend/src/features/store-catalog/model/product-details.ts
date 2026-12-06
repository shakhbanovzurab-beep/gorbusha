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

/**
 * Every offer of one product across the market rows currently loaded, with the suppliers behind them.
 * The clicked row's own offer is guaranteed to be present even if its supplier is filtered elsewhere.
 */
export function productDetailsOf(rows: readonly StoreProductRow[], current: StoreProductRow): ProductDetails {
  const offers = new Map<string, CatalogOffer>();
  for (const row of rows) {
    if (row.product.key !== current.product.key) continue;
    for (const offer of row.product.offers) offers.set(offer.id, offer);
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
