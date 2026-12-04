"use client";

import { useState } from "react";

import { FileDown, FileSpreadsheet, FileText, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { CatalogFilters, CatalogRow, CatalogSort } from "@/features/prices/domain/catalog-view";

import {
  createCatalogExport,
  type ExportFormat,
  type ExportScope,
  openExport,
  waitForCatalogExport,
} from "../model/exports-api";

export type { ExportFormat, ExportScope };

const FIELDS = [
  { key: "name", label: "Название" },
  { key: "brand", label: "Бренд" },
  { key: "category", label: "Категория" },
  { key: "purchase", label: "Закупка" },
  { key: "supplier", label: "Поставщик" },
  { key: "offers_count", label: "Всего предложений" },
  { key: "sale", label: "Цена продажи" },
  { key: "margin", label: "Маржа" },
  { key: "stock", label: "Остаток" },
  { key: "country", label: "Страна" },
  { key: "sku", label: "Артикул" },
  { key: "currency", label: "Валюта" },
  { key: "updated_at", label: "Обновлено" },
] as const;

function rowsForScope(
  scope: ExportScope,
  all: CatalogRow[],
  filtered: CatalogRow[],
  selected: CatalogRow[],
): CatalogRow[] {
  if (scope === "selected") return selected;
  if (scope === "filtered") return filtered;
  return all;
}

const FORMATS: { key: ExportFormat; label: string; icon: typeof FileText }[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
];

/** The export form; it mounts on every open, so the scope and fields always start fresh. */
export function ExportForm({
  all,
  filtered,
  selected,
  filters,
  sort,
  initialScope,
  onClose,
}: {
  all: CatalogRow[];
  filtered: CatalogRow[];
  selected: CatalogRow[];
  filters: CatalogFilters;
  sort: CatalogSort;
  initialScope?: ExportScope;
  onClose: () => void;
}) {
  const [format, setFormat] = useState<ExportFormat>("xlsx");
  const [scope, setScope] = useState<ExportScope>(initialScope ?? "filtered");
  const [fields, setFields] = useState<Set<string>>(
    new Set(["name", "brand", "purchase", "supplier", "country", "sale", "margin"]),
  );
  const [busy, setBusy] = useState(false);

  const source = rowsForScope(scope, all, filtered, selected);
  const canExport = source.length > 0 && fields.size > 0 && !busy;

  const exportNow = () => {
    const chosen = FIELDS.filter((field) => fields.has(field.key)).map((field) => field.key);
    setBusy(true);
    void createCatalogExport({
      format,
      scope,
      fields: chosen,
      keys: source.map((row) => row.product.key),
      filters,
      sort,
    })
      .then((job) => waitForCatalogExport(job.id))
      .then((ready) => {
        openExport(ready);
        toast.success("Файл сформирован");
        onClose();
      })
      .catch((error: unknown) => toast.error("Не удалось выгрузить товары", { description: String(error) }))
      .finally(() => setBusy(false));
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
        <DialogDescription>
          Файл собирается на сервере. Ссылка на скачивание живёт 15 минут. Excel выгружает каждое предложение
          поставщика отдельной строкой — у товара с 11 предложениями будет 11 строк.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <span className="font-medium text-xs">Что выгрузить</span>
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
          <span className="font-medium text-xs">Поля</span>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
            {FIELDS.map((field) => (
              <label key={field.key} htmlFor={`export-field-${field.key}`} className="flex items-center gap-2 text-sm">
                <Checkbox
                  id={`export-field-${field.key}`}
                  checked={fields.has(field.key)}
                  onCheckedChange={() => toggleField(field.key)}
                />
                {field.label}
              </label>
            ))}
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
          Отмена
        </Button>
        <Button type="button" onClick={exportNow} disabled={!canExport}>
          {busy ? <Loader2 className="animate-spin" /> : null}
          {busy ? "Собираем…" : "Экспортировать"}
        </Button>
      </DialogFooter>
    </>
  );
}
