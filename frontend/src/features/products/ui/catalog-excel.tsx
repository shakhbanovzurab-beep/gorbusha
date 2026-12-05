"use client";

import { useState } from "react";

import { toast } from "sonner";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { Supplier } from "@/features/prices/domain/contracts";

import { CatalogExcelHead } from "./catalog-excel-head";
import { CatalogExcelRow } from "./catalog-excel-row";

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
            {lines.map(({ row, offer }, index) => (
              <CatalogExcelRow
                key={offer.id}
                row={row}
                offer={offer}
                index={index}
                saving={saving.has(row.product.key)}
                broken={broken.has(row.product.key)}
                suppliers={suppliers}
                onSave={save}
              />
            ))}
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
