export type ColumnKey = "brand" | "sale" | "offers" | "stock" | "sku" | "updated";

export const COLUMN_LABELS: Record<ColumnKey, string> = {
  brand: "Бренд, категория и характеристики",
  sale: "Продажа и наценка",
  offers: "Предложения",
  stock: "Остаток",
  sku: "Артикул",
  updated: "Обновлено",
};

export const COLUMN_ORDER: ColumnKey[] = ["brand", "sale", "offers", "stock", "sku", "updated"];

export const DEFAULT_COLUMNS: Record<ColumnKey, boolean> = {
  brand: true,
  sale: true,
  offers: true,
  stock: true,
  sku: true,
  updated: true,
};
