import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import { overlapVendorsOf } from "@/features/prices/domain/catalog-view";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { type ProductCategory, catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { type Markup, type MarkupKind, type MarkupScope, markupPercent } from "@/features/prices/domain/markup";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type CatalogRowOut = components["schemas"]["CatalogRowOut"];
type CatalogProductEditIn = components["schemas"]["CatalogProductEditIn"];
type CatalogDetailOut = components["schemas"]["CatalogDetailOut"];

export async function listCatalog(limit = 100): Promise<CatalogRow[]> {
  const rows: CatalogRow[] = [];
  let cursor: string | undefined;
  do {
    const page = await dataOf(
      apiClient.GET("/v1/catalog/products", {
        params: { query: cursor === undefined ? { limit } : { limit, cursor } },
      }),
    );
    rows.push(...page.items.map(catalogRowOf));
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
    sale?: number;
    stock?: number;
    preferredPriceListId?: string | null;
    preferredPlace?: string | null;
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
  if (changes.sale !== undefined) body.sale = changes.sale;
  if (changes.stock !== undefined) body.stock = changes.stock;
  if ("preferredPriceListId" in changes) {
    body.preferred_price_list_id = changes.preferredPriceListId ?? null;
    body.preferred_place = changes.preferredPlace ?? null;
  }
  const detail = await dataOf(apiClient.PATCH("/v1/catalog/products/by-key", { params: { query: { key } }, body }));
  return catalogDetailOf(detail);
}

function offerOf(offer: CatalogRowOut["best_offer"]): CatalogOffer {
  return {
    id: offer.id,
    priceListId: offer.price_list_id,
    supplierId: offer.vendor_id,
    supplierName: offer.vendor,
    country: offer.country,
    categoryEmoji: offer.category_emoji,
    price: Number(offer.price),
    stock: offer.stock,
    sku: offer.sku,
    placeKey: offer.place_key,
    uploadedAt: offer.uploaded_at,
    best: true,
  };
}

function productOf(
  key: string,
  name: string,
  brand: string,
  category: string,
  offers: CatalogOffer[],
  updatedAt: string,
  storage: string | null = null,
  color: string | null = null,
  preferredPriceListId: string | null = null,
  preferredPlace: string | null = null,
): CatalogProduct {
  return {
    key,
    name,
    brand,
    storage,
    color,
    preferredPriceListId,
    preferredPlace,
    category: productCategoryOf(category),
    offers,
    best: offers.find((offer) => offer.best) ?? offers[0],
    updatedAt,
  };
}

function markupOf(kind: string, value: number, source: string | null): Markup {
  return {
    kind: kind as MarkupKind,
    value,
    source: (source === "vendor" ? "supplier" : (source ?? "none")) as MarkupScope | "none",
  };
}

export function catalogRowOf(row: CatalogRowOut): CatalogRow {
  const offer = offerOf(row.best_offer);
  const markup = markupOf(row.markup.kind, Number(row.markup.value), row.markup.source);
  const purchase = Number(row.purchase);
  return {
    product: productOf(row.key, row.name, row.brand, row.category, [offer], row.updated_at, row.storage, row.color),
    markup,
    purchase,
    sale: Number(row.sale),
    margin: Number(row.margin),
    marginPercent: Number(row.margin_percent),
    markupPercent: markupPercent(purchase, markup),
    stock: row.stock,
    offersCount: row.offers_count,
    overlapVendors: row.overlap_vendors,
  };
}

function catalogDetailOf(detail: CatalogDetailOut): CatalogRow {
  const offers = detail.offers.map((offer) => ({
    id: offer.id,
    priceListId: offer.price_list_id,
    supplierId: offer.vendor_id,
    supplierName: offer.vendor,
    country: offer.country,
    categoryEmoji: offer.category_emoji,
    price: Number(offer.price),
    stock: offer.stock,
    sku: offer.sku,
    placeKey: offer.place_key,
    uploadedAt: offer.uploaded_at,
    best: offer.id === detail.best_offer_id,
  }));
  const markup = markupOf(detail.markup.kind, Number(detail.markup.value), detail.markup.source);
  return {
    product: productOf(
      detail.product.key,
      detail.product.name,
      detail.product.brand,
      detail.product.category,
      offers,
      detail.updated_at,
      detail.product.storage,
      detail.product.color,
      detail.product.preferred_price_list_id,
      detail.product.preferred_place,
    ),
    markup,
    purchase: Number(detail.purchase),
    sale: Number(detail.sale),
    margin: Number(detail.margin),
    marginPercent: Number(detail.margin_percent),
    markupPercent: markupPercent(Number(detail.purchase), markup),
    stock: detail.stock,
    offersCount: detail.offers.length,
    overlapVendors: overlapVendorsOf(offers),
  };
}

/** Aggregates that need every offer, not just the best one of each product. */
export interface CatalogAnalyticsSummary {
  products: number;
  offers: number;
  suppliers: number;
  inStock: number;
  averageMargin: number;
  savings: number;
  suppliersTop: { name: string; wins: number; offers: number }[];
  countriesTop: { code: string; wins: number; offers: number }[];
  opportunities: { name: string; best: number; highest: number; spread: number; margin: number }[];
}

export async function readCatalogAnalytics(): Promise<CatalogAnalyticsSummary> {
  const out = await dataOf(apiClient.GET("/v1/catalog/analytics"));
  return {
    products: out.products,
    offers: out.offers,
    suppliers: out.suppliers,
    inStock: out.in_stock,
    averageMargin: Number(out.average_margin_percent),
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
      margin: Number(item.margin_percent),
    })),
  };
}
