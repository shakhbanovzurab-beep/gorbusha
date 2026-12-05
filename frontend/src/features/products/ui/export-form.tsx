"use client";

import { useState } from "react";

import { FileDown, FileSpreadsheet, FileText, Loader2, Printer } from "lucide-react";
import { toast } from "sonner";

import {
  ExportFieldsPicker,
  type ExportFormatOption,
  ExportFormatPicker,
  type ExportScopeOption,
  ExportScopePicker,
} from "@/components/export-options";
import { Button } from "@/components/ui/button";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { CatalogFilters, CatalogRow, CatalogSort } from "@/features/prices/domain/catalog-view";
import { downloadBlob } from "@/features/prices/domain/export";

import {
  createCatalogExport,
  type ExportFormat,
  type ExportScope,
  openExport,
  waitForCatalogExport,
} from "../model/exports-api";
import { exportCatalogPdf } from "../model/pdf-api";
import { type ExportFieldKey, EXPORT_FIELDS as FIELDS } from "./export-fields";
import { CATEGORY_LABELS, shortDate } from "./format";

export type { ExportFormat, ExportScope };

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

type Format = ExportFormat | "pdf";

const FORMATS: ExportFormatOption<Format>[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

const SCOPE_OPTIONS: ExportScopeOption<ExportScope>[] = [
  { key: "all", label: "Все" },
  { key: "filtered", label: "Фильтр" },
  { key: "selected", label: "Выбрано" },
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
  const [format, setFormat] = useState<Format>("xlsx");
  const [scope, setScope] = useState<ExportScope>(initialScope ?? "filtered");
  const [fields, setFields] = useState<Set<ExportFieldKey>>(new Set(["name", "brand", "purchase", "country"]));
  const [busy, setBusy] = useState(false);

  const source = rowsForScope(scope, all, filtered, selected);
  const counts = { all: all.length, filtered: filtered.length, selected: selected.length };
  const canExport = source.length > 0 && fields.size > 0 && !busy;

  const exportNow = () => {
    const chosen = FIELDS.filter((field) => fields.has(field.key)).map((field) => field.key);
    if (format === "pdf") {
      setBusy(true);
      void exportCatalogPdf({
        title: "Каталог товаров",
        fields: chosen.map((field) => (field === "purchase" ? "price" : field)),
        rows: source.map((row) => ({
          sku: row.product.best.sku ?? "",
          name: row.product.name,
          brand: row.product.brand,
          category: CATEGORY_LABELS[row.product.category],
          country: row.product.best.country?.toUpperCase() ?? "",
          purchase: row.purchase,
          offers_count: row.offersCount,
          stock: row.stock,
          currency: "RUB",
          updated_at: shortDate(row.product.updatedAt),
        })),
      })
        .then((blob) => {
          downloadBlob("Каталог товаров.pdf", blob);
          toast.success("PDF сформирован на сервере");
          onClose();
        })
        .catch(() => toast.error("Не удалось сформировать PDF"))
        .finally(() => setBusy(false));
      return;
    }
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

  const toggleField = (key: ExportFieldKey) =>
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
          Файл собирается на сервере. Ссылка на скачивание живёт 15 минут. Excel выгружает каждое предложение из
          прайс-листа отдельной строкой — у товара с 11 предложениями будет 11 строк.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <ExportScopePicker
          value={scope}
          onChange={setScope}
          options={SCOPE_OPTIONS.map((option) => ({
            ...option,
            label: `${option.label} · ${counts[option.key]}`,
            disabled: option.key === "selected" && selected.length === 0,
          }))}
        />

        <ExportFormatPicker value={format} onChange={setFormat} options={FORMATS} />

        <ExportFieldsPicker fields={FIELDS} chosen={fields} onToggle={toggleField} idPrefix="export-field" />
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
