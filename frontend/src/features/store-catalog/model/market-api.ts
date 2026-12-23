import type { CatalogOffer } from "@/features/prices/domain/catalog";
import { type ProductCategory, productCategoryOf } from "@/features/prices/domain/categories";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import { isNotFound } from "@/lib/api/errors";
import type { components } from "@/lib/api/generated/schema";

import type { SupplierProfile, SupplierStatus } from "../domain/supplier";
import { spreadOf } from "../model/market-view";
import type { StoreProductRow } from "../model/products";

type MarketOfferOut = components["schemas"]["MarketOfferOut"];
type MarketRowOut = components["schemas"]["MarketRowOut"];
type MarketSupplierOut = components["schemas"]["MarketSupplierOut"];

// Последняя загруженная витрина: повторное открытие раздела показывает её сразу, а свежая
// приходит фоном (ETag отвечает 304, если ничего не изменилось).
let lastMarket: StoreProductRow[] | null = null;
let pending: Promise<StoreProductRow[]> | null = null;
// Номер начатого чтения и того, чей ответ хранится: опоздавший старый ответ не заменяет новый.
let started = 0;
let kept = 0;

/** The market rows loaded last in this tab, or null before the first load. */
export function cachedMarket(): StoreProductRow[] | null {
  return lastMarket;
}

/** Starts loading the market in the background, once, so the catalogue opens with it ready. */
export function prefetchMarket(): void {
  if (lastMarket === null) void listMarket().catch(() => undefined);
}

/**
 * The market has changed: a request already on its way may have left before the change, so the next reader
 * must not join it.
 */
export function marketChanged(): void {
  pending = null;
}

/**
 * The whole market: one bulk request when the backend serves it, the page loop otherwise.
 * Concurrent callers share one request; the answer is kept for the next opening.
 */
export function listMarket(limit = 100): Promise<StoreProductRow[]> {
  pending ??= startLoading(limit);
  return pending;
}

function startLoading(limit: number): Promise<StoreProductRow[]> {
  started += 1;
  const run = started;
  const request = loadMarket(limit)
    .then((rows) => {
      if (run > kept) {
        kept = run;
        lastMarket = rows;
      }
      return rows;
    })
    .finally(() => {
      if (pending === request) pending = null;
    });
  return request;
}

async function loadMarket(limit: number): Promise<StoreProductRow[]> {
  try {
    const bulk = await dataOf(apiClient.GET("/api/v2/catalog/market/bulk", { headers: { "X-Portal-Role": "store" } }));
    return bulk.items.flatMap(rowsOf);
  } catch (error) {
    // Постраничный обход — только для бэкенда без снимка: на перегрузке он превратил бы один запрос в сотню.
    if (!isNotFound(error)) throw error;
    return listMarketPages(limit);
  }
}

async function listMarketPages(limit: number): Promise<StoreProductRow[]> {
  const rows: StoreProductRow[] = [];
  let cursor: string | undefined;
  do {
    const page = await dataOf(
      apiClient.GET("/v1/catalog/market", {
        params: { query: cursor === undefined ? { limit } : { limit, cursor } },
        headers: { "X-Portal-Role": "store" },
      }),
    );
    rows.push(...page.items.flatMap(rowsOf));
    cursor = page.next_cursor ?? undefined;
  } while (cursor !== undefined);
  return rows;
}

/** The real supplier directory: only suppliers that currently have goods in the market. */
export async function listMarketSuppliers(): Promise<SupplierProfile[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/market/suppliers", { headers: { "X-Portal-Role": "store" } }));
  return page.items.map(supplierOf);
}

function supplierOf(row: MarketSupplierOut): SupplierProfile {
  return {
    id: row.id,
    name: row.name,
    city: row.city,
    status: row.status as SupplierStatus,
    rating: row.rating === null || Number(row.rating) === 0 ? null : Number(row.rating),
    contactName: row.contact_name,
    phone: row.phone,
    telegramUsername: row.telegram_username,
    minOrder: row.min_order ?? 0,
    products: row.products,
    offers: row.offers,
    minPrice: row.min_price === null ? null : Number(row.min_price),
    maxPrice: row.max_price === null ? null : Number(row.max_price),
    categories: row.categories.map((category) => productCategoryOf(category)),
    updatedAt: row.updated_at,
    avatarUrl: row.avatar_url ?? null,
  };
}

function rowsOf(row: MarketRowOut): StoreProductRow[] {
  const items = row.offers ?? [];
  const offers = items.length > 0 ? items.map((item) => offerOf(row, item)) : [rowOffer(row)];
  return offers.map((offer) => {
    const product = {
      key: row.key,
      name: row.name,
      brand: row.brand,
      storage: row.storage,
      color: row.color ?? null,
      sameness: row.sameness || row.key,
      category: row.category as ProductCategory,
      offers,
      best: offer,
      updatedAt: row.updated_at,
    };
    return {
      rowKey: `${row.catalog_product_id}:${offer.id}`,
      productId: row.catalog_product_id,
      product,
      best: offer,
      price: offer.price,
      salePrice: offer.price,
      stock: offer.stock,
      supplierCount: row.supplier_count,
      offersCount: offers.length,
      offerSpread: spreadOf(product),
    };
  });
}

function offerOf(row: MarketRowOut, item: MarketOfferOut): CatalogOffer {
  return {
    id: item.id,
    priceListId: row.listing_id,
    supplierId: row.supplier.id,
    supplierName: row.supplier.name,
    country: item.country,
    categoryEmoji: item.category_emoji,
    price: Number(item.price),
    stock: item.stock,
    sku: item.sku,
    uploadedAt: item.uploaded_at,
  };
}

function rowOffer(row: MarketRowOut): CatalogOffer {
  return {
    id: row.listing_id,
    priceListId: row.listing_id,
    supplierId: row.supplier.id,
    supplierName: row.supplier.name,
    country: null,
    categoryEmoji: null,
    price: Number(row.price),
    stock: row.stock,
    sku: null,
    uploadedAt: row.updated_at,
  };
}
