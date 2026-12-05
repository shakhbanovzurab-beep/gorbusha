import type { ExportFieldOption } from "@/components/export-options";

export type ExportFieldKey =
  | "name"
  | "brand"
  | "category"
  | "purchase"
  | "offers_count"
  | "stock"
  | "country"
  | "sku"
  | "currency"
  | "updated_at";

export const EXPORT_FIELDS: ExportFieldOption<ExportFieldKey>[] = [
  { key: "name", label: "Название" },
  { key: "brand", label: "Бренд" },
  { key: "category", label: "Категория" },
  { key: "purchase", label: "Цена" },
  { key: "offers_count", label: "Всего предложений" },
  { key: "stock", label: "Остаток" },
  { key: "country", label: "Страна" },
  { key: "sku", label: "Артикул" },
  { key: "currency", label: "Валюта" },
  { key: "updated_at", label: "Обновлено" },
];
