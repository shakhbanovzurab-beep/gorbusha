export type ColumnKey = "brand" | "offers" | "stock" | "updated";

export const COLUMN_LABELS: Record<ColumnKey, string> = {
  brand: "Бренд и категория",
  offers: "Предложения",
  stock: "Остаток",
  updated: "Обновлено",
};

export const COLUMN_ORDER: ColumnKey[] = ["brand", "offers", "stock", "updated"];

export const DEFAULT_COLUMNS: Record<ColumnKey, boolean> = {
  brand: true,
  offers: true,
  stock: true,
  updated: true,
};
