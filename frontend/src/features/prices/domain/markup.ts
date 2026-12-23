/** Where a markup rule applies. The most specific match wins: product, then category, then supplier, then all. */
export type MarkupScope = "all" | "category" | "supplier" | "product";
export type MarkupKind = "percent" | "fixed";

export interface Markup {
  kind: MarkupKind;
  value: number;
  source: MarkupScope | "none";
}

export const NO_MARKUP: Markup = { kind: "percent", value: 0, source: "none" };

const PRICE_STEP = 50;

/** Цена продажи в рублях: процентная наценка округляет вверх до 50 ₽, фикс — до целого рубля. */
export function priceWithMarkup(purchase: number, markup: Markup): number {
  const raw = markup.kind === "percent" ? purchase * (1 + markup.value / 100) : purchase + markup.value;
  if (markup.kind === "percent" && markup.value > 0) {
    const steps = raw / PRICE_STEP;
    const tolerance = Number.EPSILON * Math.max(1, Math.abs(steps)) * 4;
    return Math.max(0, Math.ceil(steps - tolerance) * PRICE_STEP);
  }
  return Math.max(0, Math.round(raw));
}

/** The markup as a percentage of the purchase price, for averages and the fixed-sum rules. */
export function markupPercent(purchase: number, markup: Markup): number {
  if (purchase <= 0) return 0;
  return markup.kind === "percent" ? markup.value : (markup.value / purchase) * 100;
}
