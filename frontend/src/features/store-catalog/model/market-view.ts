import type { CatalogProduct } from "@/features/prices/domain/catalog";
import { countryName } from "@/features/prices/domain/places";

import type { StoreMarkup } from "../domain/markup";
import { priceWithMarkup } from "../domain/markup";
import type { StoreProductRow } from "./products";

/** The price range of a product's offers: the wider it is, the more there is to win by choosing a supplier. */
export function spreadOf(product: CatalogProduct): number {
  if (product.offers.length < 2) return 0;
  const prices = product.offers.map((offer) => offer.price);
  return Math.max(...prices) - Math.min(...prices);
}

/** Apply the store's markup to every row; the supplier's price stays as the purchase cost. */
export function withStoreMarkup(rows: StoreProductRow[], markup: StoreMarkup): StoreProductRow[] {
  return rows.map((row) => ({ ...row, salePrice: priceWithMarkup(row.price, markup) }));
}

/** Brand options for the advanced filter, one per brand present in the market. */
export const brandOptions = (rows: StoreProductRow[]): string[] =>
  [...new Set(rows.map((row) => row.product.brand))].sort((left, right) => left.localeCompare(right, "ru"));

/** Country options for the advanced filter, from every offer's place. */
export const countryOptions = (rows: StoreProductRow[]): string[] =>
  [
    ...new Set(
      rows.flatMap((row) =>
        row.product.offers.map((offer) => offer.country).filter((code): code is string => code !== null),
      ),
    ),
  ].sort((left, right) => countryName(left).localeCompare(countryName(right), "ru"));
