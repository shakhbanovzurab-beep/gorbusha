"use client";

import { useState } from "react";

import { toast } from "sonner";

import { VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CatalogExcelCells, type ExcelLine } from "./catalog-excel-row";

const COLUMNS: VirtualTableColumn[] = [
  { key: "index", header: "#", width: "52px", align: "end" },
  { key: "name", header: "Название", width: "minmax(260px, 1fr)" },
  { key: "brand", header: "Бренд", width: "120px" },
  { key: "category", header: "Категория", width: "140px" },
  { key: "storage", header: "Память", width: "96px" },
  { key: "color", header: "Цвет", width: "120px" },
  { key: "country", header: "Страна", width: "76px", align: "center" },
  { key: "purchase", header: "Закупка", width: "112px", align: "end" },
  { key: "sale", header: "Продажа", width: "112px", align: "end" },
  { key: "markup", header: "Наценка", width: "84px", align: "end" },
  { key: "stock", header: "Остаток", width: "92px", align: "end" },
  { key: "sku", header: "Артикул", width: "150px" },
  { key: "updated", header: "Обновлён", width: "100px" },
];

/**
 * The catalogue as an Excel-like sheet: one line per offer, every value editable in place. The
 * product's cells repeat on its lines and change the product; the offer's country, purchase
 * price, stock and SKU change that offer. Lines are virtualised, so thousands stay fast.
 */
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

  const lines: ExcelLine[] = rows.flatMap((row) => row.product.offers.map((offer) => ({ row, offer })));

  return (
    <VirtualTable
      rows={lines}
      columns={COLUMNS}
      rowKey={(line) => line.offer.id}
      estimateSize={44}
      minWidth="1460px"
      ariaLabel="Каталог в режиме Excel"
      rowClassName={(line) => (line.offer.id === line.row.product.best.id ? "bg-emerald-500/5" : undefined)}
      renderCells={(line, index) => (
        <CatalogExcelCells
          line={line}
          index={index}
          saving={saving.has(line.row.product.key)}
          broken={broken.has(line.row.product.key)}
          onSave={save}
        />
      )}
    />
  );
}
