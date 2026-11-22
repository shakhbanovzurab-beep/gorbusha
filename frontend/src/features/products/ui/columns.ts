export type ColumnKey = "brand" | "offers" | "markup" | "sale" | "margin" | "stock" | "updated";

export const COLUMN_LABELS: Record<ColumnKey, string> = {
  brand: "Бренд и категория",
  offers: "Предложения",
  markup: "Наценка",
  sale: "Цена продажи",
  margin: "Маржа",
  stock: "Остаток",
  updated: "Обновлено",
};

export const COLUMN_ORDER: ColumnKey[] = ["brand", "offers", "markup", "sale", "margin", "stock", "updated"];

export const DEFAULT_COLUMNS: Record<ColumnKey, boolean> = {
  brand: true,
  offers: true,
  markup: true,
  sale: true,
  margin: true,
  stock: true,
  updated: true,
};
