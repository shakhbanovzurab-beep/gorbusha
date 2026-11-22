import { categoryOf, type ProductCategory } from "./categories";
import type { PriceList, PriceListKind, PriceProduct } from "./contracts";

/** A number for each kind of file: current stock, a pre-order list, a supplier's price list. */
export type SourceCounts = Record<PriceListKind, number>;

export interface DashboardData {
  /** Unique products across every list, told apart by brand and name. */
  products: number;
  productsBySource: SourceCounts;
  /** Offers: one product in one country at one price. */
  batches: number;
  batchesBySource: SourceCounts;
  /** Sum of the stock the supplier gave, and that stock at its price. */
  units: number;
  value: number;
  minPrice: number | null;
  maxPrice: number | null;
  brands: { label: string; value: number }[];
  categories: { key: ProductCategory; value: number }[];
  countries: { code: string; value: number }[];
}

const counts = (): SourceCounts => ({ stock: 0, preorder: 0, price: 0 });

const normalize = (name: string) => name.trim().toLocaleLowerCase().replace(/\s+/g, " ");

const sorted = (values: Map<string, number>, limit: number) =>
  [...values.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0])).slice(0, limit);

/**
 * Everything the dashboard shows, counted from the imported products. Products are unique across lists by
 * brand and name; batches are every offer, so one product in five countries is five batches.
 */
export function dashboardOf(lists: PriceList[], products: Record<string, PriceProduct[]>): DashboardData {
  const productsBySource = counts();
  const batchesBySource = counts();
  const unique = new Map<string, PriceProduct>();
  const countries = new Map<string, number>();
  let batches = 0;
  let units = 0;
  let value = 0;
  let minPrice = Number.POSITIVE_INFINITY;
  let maxPrice = 0;

  for (const list of lists) {
    const seen = new Set<string>();
    for (const product of products[list.id] ?? []) {
      const key = `${product.brand}|${normalize(product.name)}`;
      seen.add(key);
      if (!unique.has(key)) unique.set(key, product);
      for (const offer of product.offers) {
        batches += 1;
        batchesBySource[list.kind] += 1;
        if (offer.stock !== null) {
          units += offer.stock;
          value += offer.price * offer.stock;
        }
        minPrice = Math.min(minPrice, offer.price);
        maxPrice = Math.max(maxPrice, offer.price);
        if (offer.place?.kind === "country")
          countries.set(offer.place.code, (countries.get(offer.place.code) ?? 0) + 1);
      }
    }
    productsBySource[list.kind] += seen.size;
  }

  const brands = new Map<string, number>();
  const categories = new Map<string, number>();
  for (const product of unique.values()) {
    brands.set(product.brand, (brands.get(product.brand) ?? 0) + 1);
    const category = categoryOf(product);
    categories.set(category, (categories.get(category) ?? 0) + 1);
  }

  return {
    products: unique.size,
    productsBySource,
    batches,
    batchesBySource,
    units,
    value,
    minPrice: batches > 0 ? minPrice : null,
    maxPrice: batches > 0 ? maxPrice : null,
    brands: sorted(brands, 10).map(([label, value]) => ({ label, value })),
    categories: sorted(categories, 10).map(([key, value]) => ({ key: key as ProductCategory, value })),
    countries: sorted(countries, 12).map(([code, value]) => ({ code, value })),
  };
}
