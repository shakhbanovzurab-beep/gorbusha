import { type CatalogFilters, type CatalogSort, EMPTY_FILTERS } from "@/features/prices/domain/catalog-view";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type SavedViewOut = components["schemas"]["SavedViewOut"];

export interface SavedView {
  id: string;
  name: string;
  filters: CatalogFilters;
  sort: CatalogSort;
  system: boolean;
}

const SORTS: CatalogSort[] = ["name", "price-asc", "price-desc", "margin-desc", "offers-desc", "updated-desc"];

/** The toolbar's state in the shape both saved views and export jobs store on the server. */
export function filtersForApi(filters: CatalogFilters, sort: CatalogSort): Record<string, unknown> {
  return {
    query: filters.query || null,
    categories: filters.categories,
    vendors: filters.suppliers,
    stock: filters.stock,
    min_price: filters.minPrice,
    max_price: filters.maxPrice,
    min_offers: filters.minOffers,
    price_list_id: filters.priceListId,
    sort,
  };
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function filtersFromApi(
  raw: Record<string, unknown>,
  sortRaw: Record<string, unknown>,
): { filters: CatalogFilters; sort: CatalogSort } {
  const stock = raw.stock;
  const sortValue = sortRaw.sort ?? raw.sort;
  return {
    filters: {
      query: typeof raw.query === "string" ? raw.query : "",
      categories: stringList(raw.categories),
      suppliers: stringList(raw.vendors),
      stock: stock === "in" || stock === "out" ? stock : "all",
      minOffers: typeof raw.min_offers === "number" ? raw.min_offers : 1,
      minPrice: numberOrNull(raw.min_price),
      maxPrice: numberOrNull(raw.max_price),
      priceListId: typeof raw.price_list_id === "string" ? raw.price_list_id : null,
    },
    sort: SORTS.includes(sortValue as CatalogSort) ? (sortValue as CatalogSort) : "name",
  };
}

function viewOf(row: SavedViewOut): SavedView {
  const parsed = filtersFromApi(row.filters, row.sort);
  return { id: row.id, name: row.name, filters: parsed.filters, sort: parsed.sort, system: row.system };
}

export async function listSavedViews(): Promise<SavedView[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/views"));
  return page.items.map(viewOf);
}

export async function createSavedView(name: string, filters: CatalogFilters, sort: CatalogSort): Promise<SavedView> {
  return viewOf(
    await dataOf(
      apiClient.POST("/v1/catalog/views", {
        body: { name, filters: filtersForApi(filters, sort), sort: { sort } },
      }),
    ),
  );
}

export async function deleteSavedView(id: string): Promise<void> {
  await dataOf(apiClient.DELETE("/v1/catalog/views/{view_id}", { params: { path: { view_id: id } } }));
}

export { EMPTY_FILTERS };
