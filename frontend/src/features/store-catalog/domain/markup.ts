/** The store's markup over the supplier's price: a share of the purchase or a fixed sum. */
export type StoreMarkupKind = "percent" | "fixed";

export interface StoreMarkup {
  kind: StoreMarkupKind;
  value: number;
}

export const NO_MARKUP: StoreMarkup = { kind: "percent", value: 0 };

/** The retail price in whole roubles, rounded half up and never negative. */
export function priceWithMarkup(price: number, markup: StoreMarkup): number {
  const raw = markup.kind === "percent" ? price * (1 + markup.value / 100) : price + markup.value;
  return Math.max(0, Math.round(raw));
}

/** The markup in roubles for one price, for the table and the export. */
export function markupAmount(price: number, markup: StoreMarkup): number {
  return priceWithMarkup(price, markup) - price;
}

export function markupLabel(markup: StoreMarkup): string {
  return markup.kind === "percent" ? `${markup.value}%` : `${markup.value} ₽`;
}
