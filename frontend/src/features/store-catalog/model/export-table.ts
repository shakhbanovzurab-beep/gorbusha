import { countryName } from "@/features/prices/domain/places";
import type { ExportTable } from "@/features/prices/domain/export";
import { CATEGORY_LABELS, money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import { priceWithMarkup, type StoreMarkup } from "../domain/markup";
import type { StoreProductRow } from "./products";

export type StoreExportField =
  | "name"
  | "brand"
  | "category"
  | "supplier"
  | "country"
  | "purchase"
  | "markup"
  | "sale"
  | "stock"
  | "sku";

/** The visible rows as the file's cells, with the store's markup already applied. */
export function buildStoreExportTable(
  rows: StoreProductRow[],
  markup: StoreMarkup,
  fields: StoreExportField[],
): ExportTable {
  const labels: Record<StoreExportField, string> = {
    name: "Товар",
    brand: "Бренд",
    category: "Категория",
    supplier: "Поставщик",
    country: "Страна",
    purchase: "Закупка",
    markup: "Наценка",
    sale: "Цена с наценкой",
    stock: "Остаток",
    sku: "Артикул",
  };
  return {
    headers: fields.map((field) => labels[field]),
    rows: rows.map((row) =>
      fields.map((field) => {
        switch (field) {
          case "name":
            return row.product.name;
          case "brand":
            return row.product.brand;
          case "category":
            return CATEGORY_LABELS[row.product.category];
          case "supplier":
            return row.best.supplierName;
          case "country":
            return row.best.country ? countryName(row.best.country) : "";
          case "purchase":
            return money(row.price);
          case "markup":
            return money(priceWithMarkup(row.price, markup) - row.price);
          case "sale":
            return money(priceWithMarkup(row.price, markup));
          case "stock":
            return row.stock === null ? "—" : integer(row.stock);
          default:
            return row.best.sku ?? "";
        }
      }),
    ),
  };
}
