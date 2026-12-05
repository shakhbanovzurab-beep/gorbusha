import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { MarkupKind, MarkupScope } from "@/features/prices/domain/markup";
import { chipName, countryName } from "@/features/prices/domain/places";

import { CATEGORY_LABELS } from "../model/category-labels";

export { CATEGORY_LABELS };

const MONEY = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const SHORT_DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });

export const money = (value: number) => MONEY.format(value);

export const integer = (value: number) => INTEGER.format(value);

export const shortDate = (iso: string) => SHORT_DATE.format(new Date(iso));

export const SORT_LABELS = {
  name: "По названию",
  "price-asc": "Сначала дешёвые",
  "price-desc": "Сначала дорогие",
  "margin-desc": "По марже",
  "offers-desc": "Больше предложений",
  "updated-desc": "Сначала обновлённые",
} as const;

export const SCOPE_LABELS: Record<MarkupScope, string> = {
  all: "Все товары",
  category: "Категория",
  supplier: "Поставщик",
  product: "Товар",
};

/** The regional-indicator flag of a two-letter code, or an empty string. */
export function countryFlag(code: string): string {
  const value = code.trim().toUpperCase();
  if (value.length !== 2 || !/^[A-Z]{2}$/.test(value)) return "";
  return [...value].map((letter) => String.fromCodePoint(0x1f1e6 + letter.charCodeAt(0) - 65)).join("");
}

export const placeLabel = (offer: CatalogOffer) => {
  if (offer.country) return `${countryFlag(offer.country)} ${countryName(offer.country)}`.trim();
  if (offer.categoryEmoji) return chipName(offer.categoryEmoji);
  return "—";
};

export const markupLabel = (kind: MarkupKind, value: number) => {
  const sign = value > 0 ? "+" : "";
  return kind === "percent" ? `${sign}${value}%` : `${sign}${integer(value)} ₽`;
};

export const stockLabel = (stock: number | null) => {
  if (stock === null) return "—";
  return stock > 0 ? `${integer(stock)} шт` : "нет";
};
