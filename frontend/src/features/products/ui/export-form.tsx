"use client";

import { useState } from "react";

import { FileDown, FileSpreadsheet, FileText, Printer } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import {
  downloadFile,
  type ExportTable,
  printTable,
  safeFilename,
  toCsv,
  toExcelHtml,
  toMarkdown,
} from "@/features/prices/domain/export";

import { CATEGORY_LABELS, markupLabel, placeLabel, shortDate, stockLabel } from "./format";

export type ExportFormat = "xlsx" | "csv" | "md" | "pdf";
export type ExportScope = "all" | "filtered" | "selected";

const FIELDS = [
  { key: "name", label: "Название", value: (row: CatalogRow) => row.product.name },
  { key: "brand", label: "Бренд", value: (row: CatalogRow) => row.product.brand },
  { key: "category", label: "Категория", value: (row: CatalogRow) => CATEGORY_LABELS[row.product.category] },
  { key: "purchase", label: "Закупка", value: (row: CatalogRow) => row.purchase },
  { key: "supplier", label: "Поставщик", value: (row: CatalogRow) => row.product.best.supplierName },
  { key: "country", label: "Страна", value: (row: CatalogRow) => placeLabel(row.product.best) },
  { key: "offers", label: "Предложений", value: (row: CatalogRow) => row.product.offers.length },
  { key: "markup", label: "Наценка", value: (row: CatalogRow) => markupLabel(row.markup.kind, row.markup.value) },
  { key: "sale", label: "Цена продажи", value: (row: CatalogRow) => row.sale },
  { key: "margin", label: "Маржа", value: (row: CatalogRow) => row.margin },
  { key: "stock", label: "Остаток", value: (row: CatalogRow) => stockLabel(row.stock) },
  { key: "updated", label: "Обновлено", value: (row: CatalogRow) => shortDate(row.product.updatedAt) },
] as const;

const FORMATS: { key: ExportFormat; label: string; icon: typeof FileText }[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

/** The export form; it mounts on every open, so the scope and fields always start fresh. */
export function ExportForm({
  all,
  filtered,
  selected,
  initialScope,
  onClose,
}: {
  all: CatalogRow[];
  filtered: CatalogRow[];
  selected: CatalogRow[];
  initialScope?: ExportScope;
  onClose: () => void;
}) {
  const [format, setFormat] = useState<ExportFormat>("xlsx");
  const [scope, setScope] = useState<ExportScope>(initialScope ?? "filtered");
  const [filename, setFilename] = useState("Товары");
  const [fields, setFields] = useState<Set<string>>(
    new Set(["name", "brand", "purchase", "supplier", "sale", "margin"]),
  );

  const source = scope === "selected" ? selected : scope === "filtered" ? filtered : all;
  const chosen = FIELDS.filter((field) => fields.has(field.key));
  const canExport = source.length > 0 && chosen.length > 0;

  const exportNow = () => {
    const table: ExportTable = {
      headers: chosen.map((field) => field.label),
      rows: source.map((row) => chosen.map((field) => field.value(row))),
    };
    const name = safeFilename(filename);
    if (format === "xlsx") downloadFile(`${name}.xls`, toExcelHtml(table, name), "application/vnd.ms-excel");
    else if (format === "csv") downloadFile(`${name}.csv`, toCsv(table), "text/csv;charset=utf-8");
    else if (format === "md") downloadFile(`${name}.md`, toMarkdown(table), "text/markdown;charset=utf-8");
    else printTable(table, name);
    toast.success(format === "pdf" ? "Открылась печать — сохраните как PDF" : "Файл сформирован");
    onClose();
  };

  const toggleField = (key: string) =>
    setFields((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <>
      <DialogHeader>
        <DialogTitle>Экспорт товаров</DialogTitle>
        <DialogDescription>Файл собирается в браузере. PDF открывается в окне печати.</DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <Label className="text-xs">Что выгрузить</Label>
          <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
            {[
              { key: "all" as const, label: `Все · ${all.length}` },
              { key: "filtered" as const, label: `Фильтр · ${filtered.length}` },
              { key: "selected" as const, label: `Выбрано · ${selected.length}` },
            ].map((option) => (
              <button
                key={option.key}
                type="button"
                disabled={option.key === "selected" && selected.length === 0}
                onClick={() => setScope(option.key)}
                className={
                  scope === option.key
                    ? "rounded-md bg-background px-2 py-1.5 font-medium text-sm shadow-xs"
                    : "rounded-md px-2 py-1.5 text-muted-foreground text-sm hover:text-foreground disabled:opacity-40"
                }
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex gap-2">
          {FORMATS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setFormat(key)}
              className={
                format === key
                  ? "flex flex-1 flex-col items-center gap-1 rounded-lg border border-foreground/20 bg-muted/40 px-2 py-3 text-xs"
                  : "flex flex-1 flex-col items-center gap-1 rounded-lg border px-2 py-3 text-muted-foreground text-xs hover:bg-muted/40"
              }
            >
              <Icon className="size-4" />
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-2">
          <Label className="text-xs">Поля</Label>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
            {FIELDS.map((field) => (
              <label key={field.key} className="flex items-center gap-2 text-sm">
                <Checkbox checked={fields.has(field.key)} onCheckedChange={() => toggleField(field.key)} />
                {field.label}
              </label>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="export-filename" className="text-xs">
            Имя файла
          </Label>
          <Input id="export-filename" value={filename} onChange={(event) => setFilename(event.target.value)} />
        </div>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={exportNow} disabled={!canExport}>
          Экспортировать
        </Button>
      </DialogFooter>
    </>
  );
}
