"use client";

import { useState } from "react";

import { cn } from "cn";
import { toast } from "sonner";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";

import { updateCatalogProduct } from "../model/catalog-api";
import { setProductOverride } from "../model/markup-api";
import { EditableText, MarkupCell, MoneyCell, SaveMark, StockCell } from "./catalog-excel-cells";
import { CatalogExcelHead } from "./catalog-excel-head";
import { CELL, NUMBER } from "./catalog-excel-styles";
import { money } from "./format";

/** The catalogue as an editable sheet: no paging, every column of a product saved on leaving a cell. */
export function CatalogExcel({
  rows,
  onRowUpdated,
}: {
  rows: CatalogRow[];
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

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-auto rounded-xl border bg-card">
        <table className="w-full min-w-[1240px] border-collapse text-sm">
          <CatalogExcelHead />
          <tbody>
            {rows.map((row, index) => {
              const key = row.product.key;
              return (
                <tr key={key} className="border-b last:border-0 odd:bg-muted/20 hover:bg-muted/40">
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
                    <MoneyCell
                      key={row.purchase}
                      value={row.purchase}
                      label={`Закупка: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { purchase: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MarkupCell
                      key={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      value={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      label={`Наценка, %: ${row.product.name}`}
                      onCommit={(value) => save(key, () => setProductOverride(key, "percent", value))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MoneyCell
                      key={row.sale}
                      value={row.sale}
                      label={`Цена продажи: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { sale: value }))}
                    />
                  </td>
                  <td
                    className={cn(
                      NUMBER,
                      "px-2",
                      row.margin >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
                    )}
                  >
                    {row.margin >= 0 ? "+" : ""}
                    {money(row.margin)}
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <StockCell
                      key={row.stock ?? "none"}
                      value={row.stock}
                      label={`Остаток: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { stock: value }))}
                    />
                  </td>
                  <td className={cn(NUMBER, "px-2 text-muted-foreground")}>{row.offersCount}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-muted-foreground text-xs">
        Показаны все найденные товары, без страниц. Правьте ячейку и уходите из неё (или Enter) — изменение сохранится.
        Название и бренд меняют ключ товара: если такой уже есть, правка не примется. Цена продажи хранится как
        фиксированная наценка товара и переживает следующий импорт.
      </p>
    </div>
  );
}
