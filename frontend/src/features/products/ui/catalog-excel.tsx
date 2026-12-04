"use client";

import { useState } from "react";

import { cn } from "cn";
import { toast } from "sonner";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { Supplier } from "@/features/prices/domain/contracts";
import { catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { priceWithMarkup } from "@/features/prices/domain/markup";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";

import { updateCatalogOffer, updateCatalogProduct } from "../model/catalog-api";
import { setProductOverride } from "../model/markup-api";
import { CountryCodeCell, EditableText, MarkupCell, SaveMark } from "./catalog-excel-cells";
import { CatalogExcelHead } from "./catalog-excel-head";
import { CELL, NUMBER } from "./catalog-excel-styles";
import { money, shortDate, stockLabel } from "./format";

/**
 * The catalogue as an Excel-like sheet: one line per supplier offer, so a product with
 * 11 offers across countries takes 11 lines. The product's own cells repeat on every line
 * and stay editable; the offer's supplier, country, purchase, stock and SKU are read-only.
 */
export function CatalogExcel({
  rows,
  suppliers,
  onRowUpdated,
}: {
  rows: CatalogRow[];
  suppliers: Supplier[];
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}) {
  const [saving, setSaving] = useState<Set<string>>(new Set());
  const [broken, setBroken] = useState<Set<string>>(new Set());

  const save = (key: string, work: () => Promise<CatalogRow>) => {
    setSaving((current) => new Set(current).add(key));
    setBroken((current) => {
      const next = new Set(current);
      next.delete(key);
      return next;
    });
    void work()
      .then((row) => onRowUpdated(row, key))
      .catch(() => {
        setBroken((current) => new Set(current).add(key));
        toast.error("Не удалось сохранить изменения", { description: "Проверьте значение и попробуйте ещё раз." });
      })
      .finally(() =>
        setSaving((current) => {
          const next = new Set(current);
          next.delete(key);
          return next;
        }),
      );
  };

  const lines = rows.flatMap((row) => row.product.offers.map((offer) => ({ row, offer })));

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-auto rounded-xl border bg-card">
        <table className="w-full min-w-[1640px] border-collapse text-sm">
          <CatalogExcelHead />
          <tbody>
            {lines.map(({ row, offer }, index) => {
              const key = row.product.key;
              const sale = priceWithMarkup(offer.price, row.markup);
              const margin = sale - offer.price;
              const vendorOptions = suppliers.some((item) => item.id === offer.supplierId)
                ? suppliers
                : [{ id: offer.supplierId, name: offer.supplierName }, ...suppliers];
              return (
                <tr
                  key={offer.id}
                  className={cn(
                    "border-b last:border-0 odd:bg-muted/20 hover:bg-muted/40",
                    offer.id === row.product.best.id && "bg-emerald-500/5",
                  )}
                >
                  <td className="px-2 text-end align-middle text-muted-foreground text-xs tabular-nums">
                    <SaveMark index={index + 1} saving={saving.has(key)} broken={broken.has(key)} />
                  </td>
                  <td className="min-w-64 px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.name}
                      value={row.product.name}
                      label={`Название: ${row.product.name}`}
                      maxLength={300}
                      bold
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { name: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.brand}
                      value={row.product.brand}
                      label={`Бренд: ${row.product.name}`}
                      maxLength={120}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { brand: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <select
                      value={catalogCategoryCode(row.product.category)}
                      aria-label={`Категория: ${row.product.name}`}
                      onChange={(event) =>
                        save(key, () => updateCatalogProduct(key, { category: productCategoryOf(event.target.value) }))
                      }
                      className={cn(CELL, "cursor-pointer")}
                    >
                      {Object.entries(CATEGORY_LABELS).map(([code, label]) => (
                        <option key={code} value={code}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.storage ?? ""}
                      value={row.product.storage ?? ""}
                      label={`Память: ${row.product.name}`}
                      maxLength={32}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { storage: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.color ?? ""}
                      value={row.product.color ?? ""}
                      label={`Цвет: ${row.product.name}`}
                      maxLength={60}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { color: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <select
                      value={offer.supplierId}
                      aria-label={`Поставщик: ${row.product.name}, ${offer.country ?? "без страны"}`}
                      onChange={(event) =>
                        save(key, () => updateCatalogOffer(offer.id, { vendorId: event.target.value }))
                      }
                      className={cn(CELL, "cursor-pointer")}
                    >
                      {vendorOptions.map((supplier) => (
                        <option key={supplier.id} value={supplier.id}>
                          {supplier.name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <CountryCodeCell
                      value={offer.country}
                      label={`Страна: ${row.product.name}, ${offer.supplierName}`}
                      onCommit={(country) => save(key, () => updateCatalogOffer(offer.id, { country }))}
                    />
                  </td>
                  <td className={cn(NUMBER, "px-2 py-1 align-middle font-medium")}>{money(offer.price)}</td>
                  <td className={cn(NUMBER, "px-2 py-1 align-middle text-muted-foreground")}>
                    {stockLabel(offer.stock)}
                  </td>
                  <td className="px-2 py-1 align-middle font-mono text-muted-foreground text-xs">
                    {offer.sku ?? "—"}
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MarkupCell
                      key={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      value={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      label={`Наценка, %: ${row.product.name}`}
                      onCommit={(value) => save(key, () => setProductOverride(key, "percent", value))}
                    />
                  </td>
                  <td className={cn(NUMBER, "px-2 py-1 align-middle font-medium")}>{money(sale)}</td>
                  <td
                    className={cn(
                      NUMBER,
                      "px-2 py-1 align-middle",
                      margin >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
                    )}
                  >
                    {margin >= 0 ? "+" : ""}
                    {money(margin)}
                  </td>
                  <td className="whitespace-nowrap px-2 py-1 align-middle text-muted-foreground">
                    {shortDate(offer.uploadedAt)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-muted-foreground text-xs">
        Excel-режим показывает каждое предложение отдельной строкой: товар с 11 предложениями занимает 11 строк.
        Название, бренд, категория, память, цвет и наценка — общие для товара и сохраняются при уходе из ячейки.
        Поставщик, страна, закупка, остаток и артикул показаны по конкретному предложению.
      </p>
    </div>
  );
}
