import type { ProductSupply } from "./supply";

/** Источник строки «Моих товаров»: закупка на платформе, ручное добавление или только склад поставщика. */
export type ProductSource = "purchase" | "manual" | "supply";
export type StockFilter = "all" | "in" | "out";
export type ProductRowAction = "move" | "markup" | "stock";

export interface StoreProduct {
  id: string | null;
  productId: string | null;
  sku: string;
  name: string;
  supplierName: string;
  category: string;
  memory: string;
  color: string;
  country: string;
  purchasePrice: number | null;
  retailPrice: number | null;
  purchased: number;
  sold: number;
  stockAdjustment: number;
  stock: number;
  source: ProductSource;
  updatedAt: number | null;
  /** Сторона поставщика, когда товар транслируется; у обычного товара её нет. */
  supply: ProductSupply | null;
  /** Страны, в которых такой же товар продают поставщики, когда у своего страна не указана. */
  similarCountries: string[];
}

export const STOCK_FILTERS: { key: StockFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "in", label: "В наличии" },
  { key: "out", label: "Нет в наличии" },
];

export const PRODUCT_SOURCE_LABELS: Record<ProductSource, string> = {
  purchase: "Закупка",
  manual: "Вручную",
  supply: "От поставщика",
};

/** Ключ строки: закупка живёт по товару каталога, ручная — по своей записи, товар поставщика — по артикулу. */
export const productKey = (product: StoreProduct) => product.productId ?? product.id ?? product.sku;

/** Маржа одной единицы: цена реализации минус закупка. */
export const unitMargin = (product: StoreProduct) =>
  product.retailPrice === null ? null : product.retailPrice - (product.purchasePrice ?? 0);
