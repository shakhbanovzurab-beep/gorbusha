import { type CatalogOffer, type CatalogProduct, stockOf } from "./catalog";
import { countryName } from "./places";
import {
  type Markup,
  type MarkupOverrides,
  type MarkupRule,
  markupPercent,
  priceWithMarkup,
  resolveMarkup,
} from "./markup";

export type StockFilter = "all" | "in" | "out";

/** Everything the catalogue toolbar can narrow down; saved views keep a copy of it. */
export interface CatalogFilters {
  query: string;
  categories: string[];
  suppliers: string[];
  stock: StockFilter;
  minOffers: number;
  minPrice: number | null;
  maxPrice: number | null;
  priceListId: string | null;
}

export const EMPTY_FILTERS: CatalogFilters = {
  query: "",
  categories: [],
  suppliers: [],
  stock: "all",
  minOffers: 1,
  minPrice: null,
  maxPrice: null,
  priceListId: null,
};

export type CatalogSort = "name" | "price-asc" | "price-desc" | "margin-desc" | "offers-desc" | "updated-desc";

/** A catalogue product with the markup applied: what the table and the product card show. */
export interface CatalogRow {
  product: CatalogProduct;
  markup: Markup;
  purchase: number;
  sale: number;
  margin: number;
  marginPercent: number;
  markupPercent: number;
  stock: number | null;
  offersCount: number;
  /** How many distinct vendors offer this product in one and the same place. */
  overlapVendors?: number;
}

export function enrichCatalog(
  products: CatalogProduct[],
  rules: MarkupRule[],
  overrides: MarkupOverrides,
): CatalogRow[] {
  return products.map((product) => {
    const markup = resolveMarkup(product, rules, overrides);
    const purchase = product.best.price;
    const sale = priceWithMarkup(purchase, markup);
    const margin = sale - purchase;
    return {
      product,
      markup,
      purchase,
      sale,
      margin,
      marginPercent: purchase > 0 ? (margin / purchase) * 100 : 0,
      markupPercent: markupPercent(purchase, markup),
      stock: stockOf(product),
      offersCount: product.offers.length,
      overlapVendors: overlapVendorsOf(product.offers),
    };
  });
}

/** The most vendors offering the product in one place: the overlap the catalogue stands on. */
export function overlapVendorsOf(offers: CatalogOffer[]): number {
  const vendors = new Map<string, Set<string>>();
  for (const offer of offers) {
    const place = offer.placeKey ?? "none";
    const known = vendors.get(place) ?? new Set<string>();
    known.add(offer.supplierId);
    vendors.set(place, known);
  }
  return Math.max(0, ...[...vendors.values()].map((group) => group.size));
}

export function filterRows(rows: CatalogRow[], filters: CatalogFilters): CatalogRow[] {
  const needle = filters.query.trim().toLocaleLowerCase();
  const categories = new Set(filters.categories);
  const suppliers = new Set(filters.suppliers);
  return rows.filter(({ product, purchase, stock, offersCount }) => {
    if (categories.size > 0 && !categories.has(product.category)) return false;
    if (suppliers.size > 0 && !product.offers.some((offer) => suppliers.has(offer.supplierId))) return false;
    if (filters.priceListId && !product.offers.some((offer) => offer.priceListId === filters.priceListId)) return false;
    if (offersCount < filters.minOffers) return false;
    if (filters.minPrice !== null && purchase < filters.minPrice) return false;
    if (filters.maxPrice !== null && purchase > filters.maxPrice) return false;
    if (filters.stock === "in" && (stock === null || stock <= 0)) return false;
    if (filters.stock === "out" && stock !== null && stock > 0) return false;
    if (!needle) return true;
    return (
      product.name.toLocaleLowerCase().includes(needle) ||
      product.brand.toLocaleLowerCase().includes(needle) ||
      product.offers.some(
        (offer) =>
          offer.supplierName.toLocaleLowerCase().includes(needle) ||
          offer.sku?.toLocaleLowerCase().includes(needle) ||
          offer.country?.toLocaleLowerCase().includes(needle) ||
          (offer.country !== null && countryName(offer.country).toLocaleLowerCase().includes(needle)),
      )
    );
  });
}

export function sortRows(rows: CatalogRow[], sort: CatalogSort): CatalogRow[] {
  return rows.toSorted((left, right) => {
    switch (sort) {
      case "price-asc":
        return left.purchase - right.purchase;
      case "price-desc":
        return right.purchase - left.purchase;
      case "margin-desc":
        return right.margin - left.margin;
      case "offers-desc":
        return right.offersCount - left.offersCount;
      case "updated-desc":
        return right.product.updatedAt.localeCompare(left.product.updatedAt);
      default:
        return left.product.name.localeCompare(right.product.name);
    }
  });
}
