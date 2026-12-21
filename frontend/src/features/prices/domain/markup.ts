import type { CatalogProduct } from "./catalog";

/** Where a markup rule applies. The most specific match wins: product, then category, then supplier, then all. */
export type MarkupScope = "all" | "category" | "supplier" | "product";
export type MarkupKind = "percent" | "fixed";

export interface MarkupRule {
  id: string;
  scope: MarkupScope;
  /** Category key, supplier id, catalogue key, or "all" for a rule that covers everything. */
  target: string;
  kind: MarkupKind;
  value: number;
  active: boolean;
  priority: number;
}

export interface Markup {
  kind: MarkupKind;
  value: number;
  source: MarkupScope | "none";
}

/** A per-product markup set from the catalogue or the product card; it beats every rule. */
export interface MarkupOverride {
  kind: MarkupKind;
  value: number;
}

export type MarkupOverrides = Record<string, MarkupOverride>;

export const NO_MARKUP: Markup = { kind: "percent", value: 0, source: "none" };

const bestRule = (rules: MarkupRule[], scope: MarkupScope, target: string): MarkupRule | undefined =>
  rules
    .filter((rule) => rule.active && rule.scope === scope && rule.target === target)
    .sort((left, right) => right.priority - left.priority)[0];

/** Product override, then a product rule, then category, supplier and the all-products rule. */
export function resolveMarkup(product: CatalogProduct, rules: MarkupRule[], overrides: MarkupOverrides): Markup {
  const override = overrides[product.key];
  if (override) return { ...override, source: "product" };

  const productRule = bestRule(rules, "product", product.key);
  if (productRule) return { kind: productRule.kind, value: productRule.value, source: "product" };

  const categoryRule = bestRule(rules, "category", product.category);
  if (categoryRule) return { kind: categoryRule.kind, value: categoryRule.value, source: "category" };

  const supplierRule = bestRule(rules, "supplier", product.best.supplierId);
  if (supplierRule) return { kind: supplierRule.kind, value: supplierRule.value, source: "supplier" };

  const allRule = bestRule(rules, "all", "all");
  if (allRule) return { kind: allRule.kind, value: allRule.value, source: "all" };

  return NO_MARKUP;
}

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
