import type { ProductCategory } from "./categories";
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
