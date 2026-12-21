/** The store's markup over the supplier's price: a share of the purchase or a fixed sum. */
export type StoreMarkupKind = "percent" | "fixed";

export interface StoreMarkup {
  kind: StoreMarkupKind;
  value: number;
}

export const NO_MARKUP: StoreMarkup = { kind: "percent", value: 0 };

const PRICE_STEP = 50;

/** Розничная цена в рублях: процентная наценка округляет вверх до 50 ₽, фикс — до целого рубля. */
export function priceWithMarkup(price: number, markup: StoreMarkup): number {
  const raw = markup.kind === "percent" ? price * (1 + markup.value / 100) : price + markup.value;
  if (markup.kind === "percent" && markup.value > 0) {
    const steps = raw / PRICE_STEP;
    const tolerance = Number.EPSILON * Math.max(1, Math.abs(steps)) * 4;
    return Math.max(0, Math.ceil(steps - tolerance) * PRICE_STEP);
  }
  return Math.max(0, Math.round(raw));
}

/** The markup in roubles for one price, for the table and the export. */
export function markupAmount(price: number, markup: StoreMarkup): number {
  return priceWithMarkup(price, markup) - price;
}

export function markupLabel(markup: StoreMarkup): string {
  return markup.kind === "percent" ? `${markup.value}%` : `${markup.value} ₽`;
}
