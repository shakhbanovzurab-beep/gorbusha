import { matchesSearch } from "@/lib/search/match";
import { rankBySearch } from "@/lib/search/rank";

import { samenessOf } from "./product-details";
import type { StoreProductRow } from "./products";

export interface OverlapOffer {
  supplierId: string;
  supplierName: string;
  price: number;
  stock: number | null;
  row: StoreProductRow;
}

/** Один и тот же товар (модель, память, ОЗУ, цвет, страна) у нескольких поставщиков. */
export interface Overlap {
  key: string;
  row: StoreProductRow;
  country: string | null;
  offers: OverlapOffer[];
  min: number;
  max: number;
  spread: number;
  /** На сколько процентов лучшая цена ниже самой высокой. */
  saving: number;
}

export type OverlapSort = "saving" | "spread" | "price" | "name";

/** Группы идентичных товаров разных поставщиков; у каждого поставщика — его лучшая цена. */
export function overlapsOf(rows: readonly StoreProductRow[]): Overlap[] {
  const groups = new Map<string, Map<string, OverlapOffer>>();
  for (const row of rows) {
    const key = samenessOf(row);
    const offers = groups.get(key) ?? new Map<string, OverlapOffer>();
    const known = offers.get(row.best.supplierId);
    if (!known || row.price < known.price) {
      offers.set(row.best.supplierId, {
        supplierId: row.best.supplierId,
        supplierName: row.best.supplierName,
        price: row.price,
        stock: row.stock,
        row,
      });
    }
    groups.set(key, offers);
  }
  const overlaps: Overlap[] = [];
  for (const [key, bySupplier] of groups) {
    if (bySupplier.size < 2) continue;
    const offers = [...bySupplier.values()].toSorted((left, right) => left.price - right.price);
    const best = offers[0] as OverlapOffer;
    const max = offers.at(-1)?.price ?? best.price;
    overlaps.push({
      key,
      row: best.row,
      country: best.row.best.country,
      offers,
      min: best.price,
      max,
      spread: max - best.price,
      saving: max > 0 ? (max - best.price) / max : 0,
    });
  }
  return overlaps;
}

function overlapFields(overlap: Overlap): (string | null | undefined)[] {
  const product = overlap.row.product;
  return [product.name, product.brand, product.category, product.storage, product.color];
}

/** Найденные по запросу группы в выбранном порядке; при поиске — сильнее совпавшие выше. */
export function visibleOverlaps(overlaps: readonly Overlap[], query: string, sort: OverlapSort): Overlap[] {
  const needle = query.trim();
  const found = needle ? overlaps.filter((overlap) => matchesSearch(needle, overlapFields(overlap))) : [...overlaps];
  const order: Record<OverlapSort, (left: Overlap, right: Overlap) => number> = {
    saving: (left, right) => right.saving - left.saving,
    spread: (left, right) => right.spread - left.spread,
    price: (left, right) => left.min - right.min,
    name: (left, right) => left.row.product.name.localeCompare(right.row.product.name, "ru"),
  };
  return rankBySearch(found, needle, overlapFields, order[sort]);
}
