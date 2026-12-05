import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { countryName } from "@/features/prices/domain/places";

import type { CatalogAnalyticsSummary } from "./catalog-api";
import { CATEGORY_LABELS } from "./category-labels";

export type Kpi = {
  products: number;
  offers: number;
  inStock: number;
  savings: number;
};

export type Bucket = { label: string; count: number };
export type CountryRow = { code: string; name: string; wins: number; offers: number };
export type ModelRow = { name: string; products: number; offers: number; averagePrice: number };
export type CategoryRow = { name: string; products: number; averagePrice: number };
export type StockSlice = { name: string; value: number };
export type Opportunity = { name: string; best: number; highest: number; spread: number };

export type CatalogAnalytics = {
  kpi: Kpi;
  prices: Bucket[];
  countries: CountryRow[];
  models: ModelRow[];
  categories: CategoryRow[];
  stock: StockSlice[];
  opportunities: Opportunity[];
};

const niceStep = (raw: number) => {
  const power = raw > 0 ? 10 ** Math.floor(Math.log10(raw)) : 1;
  const unit = raw / power;
  const nice = [1, 2, 5, 10].find((step) => unit <= step) ?? 10;
  return nice * power;
};

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const shortNumber = (value: number) => COMPACT.format(value);

function priceBuckets(rows: CatalogRow[]): Bucket[] {
  const max = Math.max(...rows.map((row) => row.purchase), 1);
  const step = niceStep(max / 6);
  const buckets = Array.from({ length: 6 }, (_, index) => ({
    label: `${shortNumber(index * step)}–${shortNumber((index + 1) * step)}`,
    count: 0,
  }));
  for (const row of rows) {
    const index = Math.min(5, Math.floor(row.purchase / step));
    buckets[index].count += 1;
  }
  return buckets;
}

function categoryRows(rows: CatalogRow[]): CategoryRow[] {
  const found = new Map<string, { products: number; price: number }>();
  for (const row of rows) {
    const entry = found.get(row.product.category) ?? { products: 0, price: 0 };
    entry.products += 1;
    entry.price += row.purchase;
    found.set(row.product.category, entry);
  }
  return [...found.entries()]
    .map(([name, value]) => ({
      name: CATEGORY_LABELS[name as keyof typeof CATEGORY_LABELS] ?? name,
      products: value.products,
      averagePrice: value.products === 0 ? 0 : value.price / value.products,
    }))
    .sort((left, right) => right.products - left.products);
}
const COLOUR =
  /\b(black|blue|white|silver|gold|graphite|midnight|starlight|pink|purple|green|red|yellow|orange|burgundy|glacier|titanium|natural|desert|teal|lavender|sage|coral|beige|navy|space|gray|grey|sierra|ultramarine|alpine)\b/gi;
const STORAGE = /\b\d+\s?(?:gb|tb)\b/gi;
const SIZE = /\b\d+\s?mm\b/gi;
const YEAR = /\b(?:19|20)\d{2}\b/g;
const PART_NUMBER = /^(?=[A-Z0-9/-]{5,}$)(?=.*[A-Z])(?=.*\d)[A-Z0-9/-]+$/;
/** The model behind a name: "iPhone 17 Pro 256Gb Orange" → "iPhone 17 Pro". */
export function modelOf(name: string): string {
  const cleaned = name
    .replace(STORAGE, " ")
    .replace(SIZE, " ")
    .replace(YEAR, " ")
    .replace(COLOUR, " ")
    .replace(/\([^)]*\)/g, " ")
    .replace(/[/-]?\b[SM]\/[ML]\b/gi, " ")
    .split(/\s+/)
    .filter((token) => token && !PART_NUMBER.test(token.replace(/[.,]/g, "")))
    .join(" ")
    .trim();
  return cleaned || name;
}

function modelRows(rows: CatalogRow[]): ModelRow[] {
  const found = new Map<string, { products: number; offers: number; price: number }>();
  for (const row of rows) {
    const name = modelOf(row.product.name);
    const entry = found.get(name) ?? { products: 0, offers: 0, price: 0 };
    entry.products += 1;
    entry.offers += row.offersCount;
    entry.price += row.purchase;
    found.set(name, entry);
  }
  return [...found.entries()]
    .map(([name, value]) => ({
      name,
      products: value.products,
      offers: value.offers,
      averagePrice: value.products === 0 ? 0 : value.price / value.products,
    }))
    .sort((left, right) => right.products - left.products || left.name.localeCompare(right.name))
    .slice(0, 10);
}

/**
 * The charts in the products' Analytics tab. Rows give the distribution, the server summary adds what
 * only the full set of offers knows: real offer totals, countries and the widest price spreads.
 */
export function catalogAnalytics(rows: CatalogRow[], summary?: CatalogAnalyticsSummary | null): CatalogAnalytics {
  const offers = rows.flatMap((row) => row.product.offers);
  const stock = [
    { name: "В наличии", value: rows.filter((row) => row.stock !== null && row.stock > 0).length },
    { name: "Нет в наличии", value: rows.filter((row) => row.stock !== null && row.stock <= 0).length },
    { name: "Не указан", value: rows.filter((row) => row.stock === null).length },
  ].filter((slice) => slice.value > 0);
  const spread = rows
    .filter((row) => row.product.offers.length > 1)
    .map((row) => {
      const best = row.product.best.price;
      const highest = Math.max(...row.product.offers.map((offer) => offer.price));
      return { name: row.product.name, best, highest, spread: highest - best };
    })
    .filter((item) => item.spread > 0);
  const inStock = rows.filter((row) => row.stock !== null && row.stock > 0).length;
  return {
    kpi: {
      products: summary?.products ?? rows.length,
      offers: summary?.offers ?? offers.length,
      inStock: summary?.inStock ?? inStock,
      savings: summary?.savings ?? spread.reduce((sum, item) => sum + item.spread, 0),
    },
    prices: priceBuckets(rows),
    countries: (summary?.countriesTop ?? []).map((item) => ({ ...item, name: countryName(item.code) })),
    models: modelRows(rows),
    categories: categoryRows(rows),
    stock,
    opportunities: summary?.opportunities ?? spread.toSorted((left, right) => right.spread - left.spread).slice(0, 8),
  };
}
