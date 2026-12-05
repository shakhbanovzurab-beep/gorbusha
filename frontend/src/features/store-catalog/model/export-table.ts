import type { ExportTable } from "@/features/prices/domain/export";
import { CATEGORY_LABELS, money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import { priceWithMarkup, type StoreMarkup } from "../domain/markup";
import type { StoreProductRow } from "./products";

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

export const DEFAULT_STORE_EXPORT_FIELDS: StoreExportField[] = [
  "sku",
  "name",
  "brand",
  "category",
  "country",
  "sale",
];

const LABELS = Object.fromEntries(STORE_EXPORT_FIELDS.map(({ key, label }) => [key, label])) as Record<
  StoreExportField,
  string
>;

/** The visible rows as the file's cells, with the store's markup already applied. */
export function buildStoreExportTable(
  rows: StoreProductRow[],
  markup: StoreMarkup,
  fields: StoreExportField[],
): ExportTable {
  return {
    headers: fields.map((field) => LABELS[field]),
    rows: rows.map((row) =>
      fields.map((field) => {
        switch (field) {
          case "sku":
            return row.best.sku ?? "";
          case "name":
            return row.product.name;
          case "brand":
            return row.product.brand;
          case "category":
            return CATEGORY_LABELS[row.product.category];
          case "supplier":
            return row.best.supplierName;
          case "country":
            return row.best.country?.toUpperCase() ?? "";
          case "purchase":
            return money(row.price);
          case "markup":
            return money(priceWithMarkup(row.price, markup) - row.price);
          case "sale":
            return money(priceWithMarkup(row.price, markup));
          default:
            return row.stock === null ? "—" : integer(row.stock);
        }
      }),
    ),
  };
}
