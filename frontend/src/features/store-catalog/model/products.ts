import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import { stockOf } from "@/features/prices/domain/catalog";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { countryName } from "@/features/prices/domain/places";

export interface StoreProductRow {
  /** The catalogue product id the draft API takes. */
  productId: string;
  product: CatalogProduct;
  best: CatalogOffer;
  price: number;
  stock: number | null;
  supplierCount: number;
  /** Offers in the current scope: all of them, or only the filtered supplier's. */
  offersCount: number;
}

export type StockFilter = "all" | "in" | "out";

export interface StoreProductFilters {
  query: string;
  suppliers: string[];
  categories: ProductCategory[];
  stock: StockFilter;
  minPrice: number | null;
  maxPrice: number | null;
}

export const EMPTY_STORE_PRODUCT_FILTERS: StoreProductFilters = {
  query: "",
  suppliers: [],
  categories: [],
  stock: "all",
  minPrice: null,
  maxPrice: null,
};

export type StoreProductSort = "name" | "price-asc" | "price-desc" | "offers-desc" | "stock-desc" | "updated-desc";

export const STORE_SORT_LABELS: Record<StoreProductSort, string> = {
  name: "По названию",
  "price-asc": "Сначала дешёвые",
  "price-desc": "Сначала дорогие",
  "offers-desc": "Больше поставщиков",
  "stock-desc": "Больше на складе",
  "updated-desc": "Сначала обновлённые",
};

export function buildStoreRows(catalog: CatalogProduct[]): StoreProductRow[] {
  return catalog.map((product) => ({
    productId: product.key,
    product,
    best: product.best,
    price: product.best.price,
    stock: stockOf(product),
    supplierCount: new Set(product.offers.map((offer) => offer.supplierId)).size,
    offersCount: product.offers.length,
  }));
}

export function filterStoreProducts(rows: StoreProductRow[], filters: StoreProductFilters): StoreProductRow[] {
  const needle = filters.query.trim().toLocaleLowerCase();
  const categories = new Set(filters.categories);
  const suppliers = new Set(filters.suppliers);
  return rows.filter(({ product, price, stock }) => {
    if (categories.size > 0 && !categories.has(product.category)) return false;
    if (suppliers.size > 0 && !product.offers.some((offer) => suppliers.has(offer.supplierId))) return false;
    if (filters.minPrice !== null && price < filters.minPrice) return false;
    if (filters.maxPrice !== null && price > filters.maxPrice) return false;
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

/**
 * When the shop filters by a supplier, the row must show that supplier's price, not another supplier's cheaper
 * offer: otherwise the supplier column contradicts the filter.
 */
export function scopeRowsToSuppliers(rows: StoreProductRow[], supplierIds: string[]): StoreProductRow[] {
  if (supplierIds.length === 0) return rows;
  const allowed = new Set(supplierIds);
  return rows.map((row) => {
    const own = row.product.offers.filter((offer) => allowed.has(offer.supplierId));
    const best = own.reduce((cheapest, offer) => (offer.price < cheapest.price ? offer : cheapest), own[0]);
    if (!best) return row;
    return {
      ...row,
      best,
      price: best.price,
      stock: best.stock,
      supplierCount: new Set(own.map((offer) => offer.supplierId)).size,
      offersCount: own.length,
    };
  });
}

export function sortStoreProducts(rows: StoreProductRow[], sort: StoreProductSort): StoreProductRow[] {
  return rows.toSorted((left, right) => {
    switch (sort) {
      case "price-asc":
        return left.price - right.price;
      case "price-desc":
        return right.price - left.price;
      case "offers-desc":
        return right.supplierCount - left.supplierCount;
      case "stock-desc":
        return (right.stock ?? -1) - (left.stock ?? -1);
      case "updated-desc":
        return right.product.updatedAt.localeCompare(left.product.updatedAt);
      default:
        return left.product.name.localeCompare(right.product.name, "ru");
    }
  });
}

/** The headline numbers above the market: size, price level, availability and supplier spread. */
export function storeProductTotals(rows: StoreProductRow[]) {
  const suppliers = new Set(rows.flatMap((row) => row.product.offers.map((offer) => offer.supplierId)));
  const inStock = rows.filter((row) => (row.stock ?? 0) > 0).length;
  const average = rows.length > 0 ? rows.reduce((sum, row) => sum + row.price, 0) / rows.length : 0;
  return { total: rows.length, suppliers: suppliers.size, inStock, average };
}

/** A row the store may order now: unknown stock counts as available, zero and below does not. */
export const availableForOrder = (row: StoreProductRow) => row.stock === null || row.stock > 0;

/** The supplier filter options of the market, one per real supplier. */
export const supplierOptions = (rows: StoreProductRow[]) =>
  [
    ...new Map(
      rows.map((row) => [row.best.supplierId, { id: row.best.supplierId, name: row.best.supplierName }]),
    ).values(),
  ].sort((left, right) => left.name.localeCompare(right.name, "ru"));

/** The market rows after the toolbar filters and the chosen order. */
export const visibleStoreRows = (rows: StoreProductRow[], filters: StoreProductFilters, sort: StoreProductSort) =>
  sortStoreProducts(scopeRowsToSuppliers(filterStoreProducts(rows, filters), filters.suppliers), sort);
