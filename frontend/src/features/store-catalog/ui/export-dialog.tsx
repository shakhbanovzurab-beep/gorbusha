"use client";

import { useState } from "react";

import { FileDown, FileSpreadsheet, FileText, Printer } from "lucide-react";
import { toast } from "sonner";

import {
  ExportFieldsPicker,
  type ExportFormatOption,
  ExportFormatPicker,
  type ExportScopeOption,
  ExportScopePicker,
} from "@/components/export-options";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  downloadBlob,
  downloadBytes,
  downloadFile,
  safeFilename,
  toCsv,
  toMarkdown,
} from "@/features/prices/domain/export";
import { toXlsx } from "@/features/prices/domain/xlsx";

import { DEFAULT_STORE_EXPORT_FIELDS, STORE_EXPORT_FIELDS, type StoreExportField } from "../domain/export-fields";
import type { StoreMarkup } from "../domain/markup";
import { buildStoreExportTable, storePdfRows } from "../model/export-table";
import { exportStorePdf } from "../model/pdf-api";
import type { StoreProductRow } from "../model/products";

type Format = "xlsx" | "csv" | "md" | "pdf";
type Scope = "all" | "filtered" | "selected";

const FORMATS: ExportFormatOption<Format>[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

const SCOPES: ExportScopeOption<Scope>[] = [
  { key: "all", label: "Все" },
  { key: "filtered", label: "Фильтр" },
  { key: "selected", label: "Выбрано" },
];

/** Exports the market rows with the store's markup already applied to the sale price. */
export function StoreExportDialog({
  open,
  onOpenChange,
  all,
  filtered,
  selectedRows,
  markup,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  all: StoreProductRow[];
  filtered: StoreProductRow[];
  selectedRows: StoreProductRow[];
  markup: StoreMarkup;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <ExportForm
          all={all}
          filtered={filtered}
          selectedRows={selectedRows}
          markup={markup}
          onClose={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}

function ExportForm({
  all,
  filtered,
  selectedRows,
  markup,
  onClose,
}: {
  all: StoreProductRow[];
  filtered: StoreProductRow[];
  selectedRows: StoreProductRow[];
  markup: StoreMarkup;
  onClose: () => void;
}) {
  const [format, setFormat] = useState<Format>("xlsx");
  const [scope, setScope] = useState<Scope>("filtered");
  const [chosen, setChosen] = useState<Set<StoreExportField>>(() => new Set(DEFAULT_STORE_EXPORT_FIELDS));
  const [busy, setBusy] = useState(false);

  const toggleField = (key: StoreExportField) =>
    setChosen((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const selected = STORE_EXPORT_FIELDS.filter((field) => chosen.has(field.key));
  const sources = { all, filtered, selected: selectedRows };
  const counts = { all: all.length, filtered: filtered.length, selected: selectedRows.length };
  const source = sources[scope];
  const table = buildStoreExportTable(
    source,
    markup,
    selected.map((field) => field.key),
  );
  const canExport = source.length > 0 && selected.length > 0 && !busy;

  const exportNow = () => {
    const name = safeFilename("Каталог с наценкой");
    if (format === "xlsx")
      downloadBytes(`${name}.xlsx`, toXlsx(table), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
    else if (format === "csv") downloadFile(`${name}.csv`, toCsv(table), "text/csv;charset=utf-8");
    else if (format === "md") downloadFile(`${name}.md`, toMarkdown(table), "text/markdown;charset=utf-8");
    else {
      setBusy(true);
      void exportStorePdf({
        title: name,
        fields: selected.map((field) => field.key),
        rows: storePdfRows(source, markup),
      })
        .then((blob) => {
          downloadBlob(`${name}.pdf`, blob);
          toast.success("PDF сформирован на сервере");
          onClose();
        })
        .catch(() => toast.error("Не удалось сформировать PDF"))
        .finally(() => setBusy(false));
      return;
    }
    toast.success("Файл сформирован");
    onClose();
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>Экспорт каталога</DialogTitle>
        <DialogDescription>
          Выгружаются строки из выбранного набора.
          <span className="block">
            Цена продажи уже включает наценку магазина{" "}
            {markup.kind === "percent" ? `${markup.value}%` : `${markup.value} ₽`}.
          </span>
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <ExportScopePicker
          value={scope}
          onChange={setScope}
          options={SCOPES.map((option) => ({
            ...option,
            label: `${option.label} · ${counts[option.key]}`,
            disabled: option.key === "selected" && selectedRows.length === 0,
          }))}
        />

        <ExportFormatPicker value={format} onChange={setFormat} options={FORMATS} />

        <ExportFieldsPicker
          fields={STORE_EXPORT_FIELDS}
          chosen={chosen}
          onToggle={toggleField}
          idPrefix="store-export"
        />
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={exportNow} disabled={!canExport}>
          {busy ? "Собираем…" : "Экспортировать"}
        </Button>
      </DialogFooter>
    </>
  );
}
