import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { ProductCategory } from "@/features/prices/domain/categories";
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
    category: category as ProductCategory,
    offers,
    best: offers[0],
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
