import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import { stockOf } from "@/features/prices/domain/catalog";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { countryName } from "@/features/prices/domain/places";
import { matchesSearch } from "@/lib/search/match";
import { rankBySearch } from "@/lib/search/rank";

import { spreadOf } from "./market-view";

export interface StoreProductRow {
  /** The row's own identity: one per supplier offer, so countries do not collapse into one position. */
  rowKey: string;
  /** The catalogue product id the draft API takes. */
  productId: string;
  product: CatalogProduct;
  best: CatalogOffer;
  /** The supplier's price: what the store pays. */
  price: number;
  /** The price with the store's markup: what the store sells for. */
  salePrice: number;
  stock: number | null;
  supplierCount: number;
  /** Offers in the current scope: all of them, or only the filtered supplier's. */
  offersCount: number;
  /** The difference between the dearest and the cheapest offer of the product. */
  offerSpread: number;
}

export type StockFilter = "all" | "in" | "out";

export interface StoreProductFilters {
  query: string;
  suppliers: string[];
  categories: ProductCategory[];
  brands: string[];
  countries: string[];
  stock: StockFilter;
  minPrice: number | null;
  maxPrice: number | null;
  minOffers: number;
  minSuppliers: number;
}

export const EMPTY_STORE_PRODUCT_FILTERS: StoreProductFilters = {
  query: "",
  suppliers: [],
  categories: [],
  brands: [],
  countries: [],
  stock: "all",
  minPrice: null,
  maxPrice: null,
  minOffers: 1,
  minSuppliers: 1,
};

export type StoreProductSort =
  | "name"
  | "price-asc"
  | "price-desc"
  | "margin-desc"
  | "spread-desc"
  | "offers-desc"
  | "stock-desc"
  | "updated-desc";

export const STORE_SORT_LABELS: Record<StoreProductSort, string> = {
  name: "По названию",
  "price-asc": "Сначала дешёвые",
  "price-desc": "Сначала дорогие",
  "margin-desc": "Больше наценка",
  "spread-desc": "Больше разброс цен",
  "offers-desc": "Больше поставщиков",
  "stock-desc": "Больше на складе",
  "updated-desc": "Сначала обновлённые",
};

export function buildStoreRows(catalog: CatalogProduct[]): StoreProductRow[] {
  return catalog.map((product) => ({
    rowKey: product.key,
    productId: product.key,
    product,
    best: product.best,
    price: product.best.price,
    salePrice: product.best.price,
    stock: stockOf(product),
    supplierCount: new Set(product.offers.map((offer) => offer.supplierId)).size,
    offersCount: product.offers.length,
    offerSpread: spreadOf(product),
  }));
}

function rowFields({ product, best }: StoreProductRow): (string | null | undefined)[] {
  return [
    product.name,
    product.brand,
    product.category,
    product.storage,
    product.color,
    ...product.offers.flatMap((offer) => [
      offer.supplierName,
      offer.sku,
      offer.country,
      offer.country === null ? null : countryName(offer.country),
    ]),
    best.supplierName,
  ];
}

export function filterStoreProducts(rows: StoreProductRow[], filters: StoreProductFilters): StoreProductRow[] {
  const query = filters.query.trim();
  const categories = new Set(filters.categories);
  const suppliers = new Set(filters.suppliers);
  const brands = new Set(filters.brands);
  const countries = new Set(filters.countries);
  const found = rows.filter((row) => {
    const { best, product, price, stock, offersCount, supplierCount } = row;
    if (categories.size > 0 && !categories.has(product.category)) return false;
    if (suppliers.size > 0 && !suppliers.has(best.supplierId)) return false;
    if (brands.size > 0 && !brands.has(product.brand)) return false;
    if (countries.size > 0 && !product.offers.some((offer) => offer.country !== null && countries.has(offer.country))) {
      return false;
    }
    if (offersCount < filters.minOffers) return false;
    if (supplierCount < filters.minSuppliers) return false;
    if (filters.minPrice !== null && price < filters.minPrice) return false;
    if (filters.maxPrice !== null && price > filters.maxPrice) return false;
    if (filters.stock === "in" && (stock === null || stock <= 0)) return false;
    if (filters.stock === "out" && stock !== null && stock > 0) return false;
    return !query || matchesSearch(query, rowFields(row));
  });
  return rankBySearch(found, query, rowFields);
}

/**
 * When the shop filters by a supplier, the row must show that supplier's price, not another supplier's cheaper
 * offer: otherwise the supplier column contradicts the filter.
 */
export function scopeRowsToSuppliers(rows: StoreProductRow[], supplierIds: string[]): StoreProductRow[] {
  if (supplierIds.length === 0) return rows;
  const allowed = new Set(supplierIds);
  return rows.filter((row) => allowed.has(row.best.supplierId));
}

function compareStoreRows(left: StoreProductRow, right: StoreProductRow, sort: StoreProductSort): number {
  switch (sort) {
    case "price-asc":
      return left.price - right.price;
    case "price-desc":
      return right.price - left.price;
    case "margin-desc":
      return right.salePrice - right.price - (left.salePrice - left.price);
    case "spread-desc":
      return right.offerSpread - left.offerSpread;
    case "offers-desc":
      return right.supplierCount - left.supplierCount;
    case "stock-desc":
      return (right.stock ?? -1) - (left.stock ?? -1);
    case "updated-desc":
      return right.product.updatedAt.localeCompare(left.product.updatedAt);
    default:
      return left.product.name.localeCompare(right.product.name, "ru");
  }
}

export function sortStoreProducts(rows: StoreProductRow[], sort: StoreProductSort, query = ""): StoreProductRow[] {
  return rankBySearch(rows, query, rowFields, (left, right) => compareStoreRows(left, right, sort));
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
  sortStoreProducts(scopeRowsToSuppliers(filterStoreProducts(rows, filters), filters.suppliers), sort, filters.query);
