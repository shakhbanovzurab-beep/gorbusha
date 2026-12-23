export type StoreExportField =
  | "sku"
  | "name"
  | "brand"
  | "category"
  | "supplier"
  | "country"
  | "purchase"
  | "markup"
  | "sale"
  | "stock";

export const STORE_EXPORT_FIELDS: { key: StoreExportField; label: string }[] = [
  { key: "sku", label: "Артикул" },
  { key: "name", label: "Товар" },
  { key: "brand", label: "Бренд" },
  { key: "category", label: "Категория" },
  { key: "supplier", label: "Поставщик" },
  { key: "country", label: "Страна" },
  { key: "purchase", label: "Закупка" },
  { key: "markup", label: "Наценка" },
  { key: "sale", label: "Продажа" },
  { key: "stock", label: "Остаток" },
];

export const DEFAULT_STORE_EXPORT_FIELDS: StoreExportField[] = ["sku", "name", "brand", "category", "country", "sale"];
