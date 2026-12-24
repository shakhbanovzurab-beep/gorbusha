import type { CatalogOffer, CatalogProduct } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { overlapVendorsOf } from "@/features/prices/domain/catalog-view";
import { productCategoryOf } from "@/features/prices/domain/categories";
import { type Markup, type MarkupKind, type MarkupScope, markupPercent } from "@/features/prices/domain/markup";
import type { components } from "@/lib/api/generated/schema";

type CatalogRowOut = components["schemas"]["CatalogRowOut"];
type CatalogBulkRowOut = components["schemas"]["CatalogBulkRowOut"];
type CatalogDetailOut = components["schemas"]["CatalogDetailOut"];

function offerOf(offer: CatalogRowOut["best_offer"], bestId: string): CatalogOffer {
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
    best: offer.id === bestId,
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
  countryPreferences: Record<string, string | null> = {},
): CatalogProduct {
  return {
    key,
    name,
    brand,
    storage,
    color,
    preferredPriceListId,
    preferredPlace,
    countryPreferences,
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

/** A row of the bulk read carries every offer; a page of the older read, only the best one. */
export function catalogRowOf(row: CatalogRowOut | CatalogBulkRowOut): CatalogRow {
  const found = "offers" in row && row.offers.length > 0 ? row.offers : [row.best_offer];
  const offers = found.map((offer) => offerOf(offer, row.best_offer.id));
  const markup = markupOf(row.markup.kind, Number(row.markup.value), row.markup.source);
  const purchase = Number(row.purchase);
  return {
    product: productOf(
      row.key,
      row.name,
      row.brand,
      row.category,
      offers,
      row.updated_at,
      row.storage,
      row.color,
      row.preferred_price_list_id,
      row.preferred_place,
      row.country_preferences ?? {},
    ),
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

export function catalogDetailOf(detail: CatalogDetailOut): CatalogRow {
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
      detail.product.country_preferences,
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
