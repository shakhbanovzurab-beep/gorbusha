import type { CatalogOffer } from "@/features/prices/domain/catalog";
import { type ProductCategory, productCategoryOf } from "@/features/prices/domain/categories";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { SupplierProfile, SupplierStatus } from "../domain/supplier";
import type { StoreProductRow } from "../model/products";

type MarketRowOut = components["schemas"]["MarketRowOut"];
type MarketSupplierOut = components["schemas"]["MarketSupplierOut"];

/** The whole market: the API pages at 100, the store screen slices and filters locally. */
export async function listMarket(limit = 100): Promise<StoreProductRow[]> {
  const rows: StoreProductRow[] = [];
  let cursor: string | undefined;
  do {
    const page = await dataOf(
      apiClient.GET("/v1/catalog/market", {
        params: { query: cursor === undefined ? { limit } : { limit, cursor } },
      }),
    );
    rows.push(...page.items.map(rowOf));
    cursor = page.next_cursor ?? undefined;
  } while (cursor !== undefined);
  return rows;
}

/** The real supplier directory: only suppliers that currently have goods in the market. */
export async function listMarketSuppliers(): Promise<SupplierProfile[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/market/suppliers"));
  return page.items.map(supplierOf);
}

function supplierOf(row: MarketSupplierOut): SupplierProfile {
  return {
    id: row.id,
    name: row.name,
    city: row.city,
    status: row.status as SupplierStatus,
    rating: row.rating === null || Number(row.rating) === 0 ? null : Number(row.rating),
    deliveryDays: row.delivery_days === 0 ? null : row.delivery_days,
    minOrder: row.min_order ?? 0,
    products: row.products,
    offers: row.offers,
    minPrice: row.min_price === null ? null : Number(row.min_price),
    maxPrice: row.max_price === null ? null : Number(row.max_price),
    categories: row.categories.map((category) => productCategoryOf(category)),
    updatedAt: row.updated_at,
  };
}

function rowOf(row: MarketRowOut): StoreProductRow {
  const offer: CatalogOffer = {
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
  return {
    productId: row.catalog_product_id,
    product: {
      key: row.key,
      name: row.name,
      brand: row.brand,
      category: row.category as ProductCategory,
      offers: [offer],
      best: offer,
      updatedAt: row.updated_at,
    },
    best: offer,
    price: Number(row.price),
    stock: row.stock,
    supplierCount: row.supplier_count,
    offersCount: row.offers_count,
  };
}
