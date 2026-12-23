import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { catalogCategoryCode, type ProductCategory } from "@/features/prices/domain/categories";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import { isNotFound } from "@/lib/api/errors";
import type { components } from "@/lib/api/generated/schema";

import { catalogDetailOf, catalogRowOf } from "./catalog-mappers";

type CatalogProductEditIn = components["schemas"]["CatalogProductEditIn"];
type CatalogOfferEditIn = components["schemas"]["CatalogOfferEditIn"];

/**
 * The whole catalogue: one bulk request when the backend serves it, the page loop otherwise.
 * The interface stays the same for callers; the fallback serves only a backend without the snapshot.
 */
export async function listCatalog(limit = 100, onPage?: (rows: CatalogRow[]) => void): Promise<CatalogRow[]> {
  try {
    const bulk = await dataOf(apiClient.GET("/api/v2/catalog/bulk", { headers: { "X-Portal-Role": "supplier" } }));
    const rows = bulk.items.map(catalogRowOf);
    onPage?.(rows);
    return rows;
  } catch (error) {
    // На перегрузке обход превратил бы один запрос в сотню.
    if (!isNotFound(error)) throw error;
    return listCatalogPages(limit, onPage);
  }
}

async function listCatalogPages(limit: number, onPage?: (rows: CatalogRow[]) => void): Promise<CatalogRow[]> {
  const rows: CatalogRow[] = [];
  let cursor: string | undefined;
  do {
    const page = await dataOf(
      apiClient.GET("/v1/catalog/products", {
        params: { query: cursor === undefined ? { limit } : { limit, cursor } },
        headers: { "X-Portal-Role": "supplier" },
      }),
    );
    const pageRows = page.items.map(catalogRowOf);
    rows.push(...pageRows);
    onPage?.(pageRows);
    cursor = page.next_cursor ?? undefined;
  } while (cursor !== undefined);
  return rows;
}

export async function readCatalogProduct(key: string): Promise<CatalogRow> {
  const detail = await dataOf(apiClient.GET("/v1/catalog/products/by-key", { params: { query: { key } } }));
  return catalogDetailOf(detail);
}

/** What the Excel-like catalogue edits by hand: every column of a product it owns. */
export async function updateCatalogProduct(
  key: string,
  changes: {
    name?: string;
    brand?: string;
    category?: ProductCategory;
    storage?: string | null;
    color?: string | null;
    purchase?: number;
    stock?: number;
    preferredPriceListId?: string | null;
    preferredPlace?: string | null;
    countryPreferences?: Record<string, string | null>;
  },
): Promise<CatalogRow> {
  const body: CatalogProductEditIn = {};
  if (changes.name !== undefined) body.name = changes.name;
  if (changes.brand !== undefined) body.brand = changes.brand;
  if (changes.category !== undefined) {
    body.category = catalogCategoryCode(changes.category) as CatalogProductEditIn["category"];
  }
  if ("storage" in changes) body.storage = changes.storage ?? "";
  if ("color" in changes) body.color = changes.color ?? "";
  if (changes.purchase !== undefined) body.purchase = changes.purchase;
  if (changes.stock !== undefined) body.stock = changes.stock;
  if ("preferredPriceListId" in changes) {
    body.preferred_price_list_id = changes.preferredPriceListId ?? null;
    body.preferred_place = changes.preferredPlace ?? null;
  }
  if (changes.countryPreferences !== undefined) {
    body.country_preferences = changes.countryPreferences;
  }
  const detail = await dataOf(apiClient.PATCH("/v1/catalog/products/by-key", { params: { query: { key } }, body }));
  return catalogDetailOf(detail);
}

/** Change one offer line: its country, purchase price, stock or SKU; the product's listing is rebuilt. */
export async function updateCatalogOffer(
  offerId: string,
  changes: { country?: string | null; price?: number; stock?: number | null; sku?: string | null },
): Promise<CatalogRow> {
  const body: CatalogOfferEditIn = {};
  if ("country" in changes) body.country = changes.country ?? null;
  if (changes.price !== undefined) body.price = changes.price;
  if ("stock" in changes) body.stock = changes.stock ?? null;
  if ("sku" in changes) body.sku = changes.sku ?? null;
  const detail = await dataOf(
    apiClient.PATCH("/v1/catalog/offers/{offer_id}", {
      params: { path: { offer_id: offerId } },
      body,
    }),
  );
  return catalogDetailOf(detail);
}

/** Aggregates that need every offer, not just the best one of each product. */
export interface CatalogAnalyticsSummary {
  products: number;
  offers: number;
  suppliers: number;
  inStock: number;
  savings: number;
  suppliersTop: { name: string; wins: number; offers: number }[];
  countriesTop: { code: string; wins: number; offers: number }[];
  opportunities: { name: string; best: number; highest: number; spread: number }[];
}

export async function readCatalogAnalytics(): Promise<CatalogAnalyticsSummary> {
  const out = await dataOf(apiClient.GET("/v1/catalog/analytics"));
  return {
    products: out.products,
    offers: out.offers,
    suppliers: out.suppliers,
    inStock: out.in_stock,
    savings: Number(out.savings),
    suppliersTop: out.suppliers_top.map((item) => ({
      name: item.name,
      wins: item.wins,
      offers: item.offers,
    })),
    countriesTop: out.countries_top.map((item) => ({
      code: item.code,
      wins: item.wins,
      offers: item.offers,
    })),
    opportunities: out.opportunities.map((item) => ({
      name: item.name,
      best: Number(item.best),
      highest: Number(item.highest),
      spread: Number(item.spread),
    })),
  };
}
