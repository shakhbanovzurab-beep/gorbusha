import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { SupplierProfile } from "../domain/supplier";
import type { StoreProductRow } from "../model/products";

type MarketRowOut = components["schemas"]["MarketRowOut"];

export async function listMarket(limit = 100): Promise<StoreProductRow[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/market", { params: { query: { limit } } }));
  return page.items.map(rowOf);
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

export function supplierProfileOf(row: StoreProductRow["product"]): SupplierProfile | null {
  const offer = row.offers[0];
  if (!offer) return null;
  return {
    id: offer.supplierId,
    name: offer.supplierName,
    legalName: offer.supplierName,
    city: "",
    address: "",
    contact: "",
    phone: "",
    email: "",
    specialization: "",
    description: "",
    since: "",
    rating: 0,
    deliveryDays: 0,
    minOrder: 0,
    status: "new",
    tags: [],
  };
}
