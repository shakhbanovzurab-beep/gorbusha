import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { markupPercent, priceWithMarkup } from "@/features/prices/domain/markup";

/**
 * The catalogue as positions: a line per offer, the way the price list itself is written. A model
 * offered from three countries is three lines, each with its own price, stock and SKU, so filters,
 * sorting and totals speak of the same lines the supplier uploaded.
 */
export function positionsOf(rows: CatalogRow[]): CatalogRow[] {
  return rows.flatMap((row) => row.product.offers.map((offer) => positionOf(row, offer)));
}

/** What tells one position from another: its offer. */
export const positionId = (row: CatalogRow): string => row.product.best.id;

function positionOf(row: CatalogRow, offer: CatalogOffer): CatalogRow {
  const sale = priceWithMarkup(offer.price, row.markup);
  const margin = sale - offer.price;
  return {
    ...row,
    product: { ...row.product, offers: [offer], best: offer },
    purchase: offer.price,
    sale,
    margin,
    marginPercent: offer.price > 0 ? (margin / offer.price) * 100 : 0,
    markupPercent: markupPercent(offer.price, row.markup),
    stock: offer.stock,
  };
}
