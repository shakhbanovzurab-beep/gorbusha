import { categoryOf, type ProductCategory } from "./categories";
import type { PriceList, PriceProduct, Supplier } from "./contracts";

/** One supplier's offer inside the unified catalogue: the same product can come from several price lists. */
export interface CatalogOffer {
  id: string;
  priceListId: string;
  supplierId: string;
  supplierName: string;
  /** ISO country of the offer, or null when the supplier marked a category instead. */
  country: string | null;
  categoryEmoji: string | null;
  price: number;
  stock: number | null;
  sku: string | null;
  /** The offer's place inside its price list: `country:KZ`, `category:📱`, `none`. */
  placeKey?: string;
  uploadedAt: string;
  /** The offer the listing calls the best purchase; the sheet marks this row. */
  best?: boolean;
}

/** A product of the catalogue with every offer found across the imported price lists, cheapest first. */
export interface CatalogProduct {
  key: string;
  name: string;
  brand: string;
  /** The attributes the supplier edits by hand; storage is also read from the name. */
  storage?: string | null;
  color?: string | null;
  /** Одинаков у одного и того же товара разных поставщиков: модель, память, ОЗУ и цвет (ADR 0097). */
  sameness?: string;
  /** The price list and place of the offer the stores see; none means the cheapest offer. */
  preferredPriceListId?: string | null;
  preferredPlace?: string | null;
  /** The price list chosen for each country; null means the cheapest offer in that country. */
  countryPreferences?: Record<string, string | null>;
  category: ProductCategory;
  offers: CatalogOffer[];
  best: CatalogOffer;
  updatedAt: string;
}

/** Brand and name, case- and space-insensitive: how the same product from two suppliers is matched. */
export function catalogKey(product: PriceProduct): string {
  return `${product.brand}|${product.name.trim().toLocaleLowerCase().replace(/\s+/g, " ")}`;
}

export function buildCatalog(
  lists: PriceList[],
  products: Record<string, PriceProduct[]>,
  suppliers: Supplier[],
): CatalogProduct[] {
  const supplierName = new Map(suppliers.map((supplier) => [supplier.id, supplier.name]));
  const grouped = new Map<
    string,
    {
      name: string;
      brand: string;
      category: ProductCategory;
      countryPreferences: Record<string, string | null>;
      offers: CatalogOffer[];
      updatedAt: string;
    }
  >();

  for (const list of lists) {
    for (const product of products[list.id] ?? []) {
      const key = catalogKey(product);
      let item = grouped.get(key);
      if (!item) {
        item = {
          name: product.name,
          brand: product.brand,
          category: categoryOf(product),
          countryPreferences: {},
          offers: [],
          updatedAt: list.uploaded_at,
        };
        grouped.set(key, item);
      }
      for (const offer of product.offers) {
        item.offers.push({
          id: `${list.id}:${offer.id}`,
          priceListId: list.id,
          supplierId: list.supplier_id,
          supplierName: supplierName.get(list.supplier_id) ?? "",
          country: offer.place?.kind === "country" ? offer.place.code : null,
          categoryEmoji: offer.place?.kind === "category" ? offer.place.emoji : null,
          price: offer.price,
          stock: offer.stock,
          sku: offer.sku,
          uploadedAt: list.uploaded_at,
        });
      }
      if (list.uploaded_at > item.updatedAt) item.updatedAt = list.uploaded_at;
    }
  }

  return [...grouped.entries()]
    .filter(([, item]) => item.offers.length > 0)
    .map(([key, item]) => {
      item.offers.sort((left, right) => left.price - right.price);
      return { key, ...item, best: item.offers[0] };
    })
    .sort((left, right) => left.name.localeCompare(right.name));
}

/** Stock across every offer; null when no supplier reported a quantity. */
export function stockOf(product: CatalogProduct): number | null {
  const known = product.offers.filter((offer) => offer.stock !== null);
  return known.length === 0 ? null : known.reduce((sum, offer) => sum + (offer.stock ?? 0), 0);
}
