/** Трансляция: что поставщики дают позиции «Моих товаров» и что магазин о ней решил. */

export type SupplyScope = "all" | "selected";
export type SupplyView = "all" | "overlaps" | "shown" | "hidden";
export type OriginFilter = "all" | "own" | "supply";

/** Наценка одного товара; общую наценку магазина она заменяет. */
export interface SupplyMarkup {
  kind: string;
  value: number;
}

/** Сторона поставщика в строке «Моих товаров»: остаток строки = своё + доступное у поставщика. */
export interface ProductSupply {
  sku: string;
  broadcast: boolean;
  supplierName: string;
  price: number | null;
  offered: number;
  ownUnits: number;
  /** Своё со знаком: минус — продано покупателям, но ещё не закуплено. */
  balance: number;
  incoming: number;
  suppliers: number;
  belowCost: boolean;
  markup: SupplyMarkup | null;
  fixedPrice: number | null;
}

export interface SupplySupplier {
  id: string;
  name: string;
  goods: number;
  enabled: boolean;
}

export interface SupplyOverview {
  enabled: boolean;
  scope: SupplyScope;
  suppliers: SupplySupplier[];
  goods: number;
  broadcast: number;
  overlaps: number;
  unpriced: number;
}

export interface SupplyOffer {
  supplierId: string;
  supplierName: string;
  price: number;
  available: number;
  chosen: boolean;
  /** Поставщик выключен в настройках трансляции. */
  excluded: boolean;
}

export interface SupplyGood {
  sku: string;
  name: string;
  country: string;
  category: string;
  memory: string;
  color: string;
  offers: SupplyOffer[];
  broadcast: boolean;
  preferredSupplierId: string | null;
  markup: SupplyMarkup | null;
  fixedPrice: number | null;
  retailPrice: number | null;
  ownUnits: number;
}

export interface SupplyNeedLine {
  supplierId: string;
  supplierName: string;
  productId: string;
  /** Код страны предложения; пусто — поставщик её не назвал. */
  country: string;
  name: string;
  price: number;
  quantity: number;
}

export interface SupplyNeed {
  sku: string;
  name: string;
  country: string;
  quantity: number;
  lines: SupplyNeedLine[];
  /** Сколько единиц сейчас нет ни у одного выбранного поставщика. */
  missing: number;
}

export const SUPPLY_VIEWS: { key: SupplyView; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "overlaps", label: "Пересечения" },
  { key: "shown", label: "В витрине" },
  { key: "hidden", label: "Не в витрине" },
];

export const ORIGIN_FILTERS: { key: OriginFilter; label: string }[] = [
  { key: "all", label: "Все источники" },
  { key: "own", label: "Свои товары" },
  { key: "supply", label: "От поставщиков" },
];

/** Из чего сложился остаток объединённой строки; у строки из одного источника пояснять нечего. */
export function stockParts(supply: ProductSupply | null): { own: number; supplier: number } | null {
  if (!supply || supply.ownUnits === 0 || supply.offered === 0) return null;
  return { own: supply.ownUnits, supplier: supply.offered };
}

/** По какому правилу считается цена товара; null — по общей наценке магазина. */
export function priceRule(good: { markup: SupplyMarkup | null; fixedPrice: number | null }): string | null {
  if (good.fixedPrice !== null) return "Своя цена";
  if (good.markup === null) return null;
  return good.markup.kind === "percent" ? `Наценка ${good.markup.value}%` : `Наценка ${good.markup.value} ₽`;
}

/** Сводка закупки: сколько единиц можно взять, на какую сумму и чего у поставщиков нет. */
export function needsTotal(needs: SupplyNeed[]): { units: number; sum: number; missing: number } {
  let units = 0;
  let sum = 0;
  let missing = 0;
  for (const need of needs) {
    missing += need.missing;
    for (const line of need.lines) {
      units += line.quantity;
      sum += line.quantity * line.price;
    }
  }
  return { units, sum, missing };
}
