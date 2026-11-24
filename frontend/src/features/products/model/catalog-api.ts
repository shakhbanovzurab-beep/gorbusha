import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { type ProductCategory, productCategoryOf } from "@/features/prices/domain/categories";
import { type Markup, type MarkupKind, type MarkupScope, markupPercent } from "@/features/prices/domain/markup";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type CatalogRowOut = components["schemas"]["CatalogRowOut"];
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
  const detail = await dataOf(apiClient.GET("/v1/catalog/products/{key}", { params: { path: { key } } }));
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
): CatalogProduct {
  return {
    key,
    name,
    brand,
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
    product: productOf(row.key, row.name, row.brand, row.category, [offer], row.updated_at),
    markup,
    purchase,
    sale: Number(row.sale),
    margin: Number(row.margin),
    marginPercent: Number(row.margin_percent),
    markupPercent: markupPercent(purchase, markup),
    stock: row.stock,
    offersCount: row.offers_count,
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
    ),
    markup,
    purchase: Number(detail.purchase),
    sale: Number(detail.sale),
    margin: Number(detail.margin),
    marginPercent: Number(detail.margin_percent),
    markupPercent: markupPercent(Number(detail.purchase), markup),
    stock: detail.stock,
    offersCount: detail.offers.length,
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
