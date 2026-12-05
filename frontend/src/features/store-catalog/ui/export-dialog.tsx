"use client";

import { useState } from "react";

import { FileDown, FileSpreadsheet, FileText, Printer } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { countryName } from "@/features/prices/domain/places";
import {
  downloadBlob,
  downloadBytes,
  downloadFile,
  safeFilename,
  toCsv,
  toMarkdown,
} from "@/features/prices/domain/export";
import { toXlsx } from "@/features/prices/domain/xlsx";

import { priceWithMarkup, type StoreMarkup } from "../domain/markup";
import { buildStoreExportTable, type StoreExportField } from "../model/export-table";
import { exportStorePdf } from "../model/pdf-api";
import type { StoreProductRow } from "../model/products";

type Format = "xlsx" | "csv" | "md" | "pdf";

const FORMATS: { key: Format; label: string; icon: typeof FileText }[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

const FIELDS: { key: StoreExportField; label: string }[] = [
  { key: "name", label: "Товар" },
  { key: "brand", label: "Бренд" },
  { key: "category", label: "Категория" },
  { key: "supplier", label: "Поставщик" },
  { key: "country", label: "Страна" },
  { key: "purchase", label: "Закупка" },
  { key: "markup", label: "Наценка" },
  { key: "sale", label: "Цена с наценкой" },
  { key: "stock", label: "Остаток" },
  { key: "sku", label: "Артикул" },
];

/** Exports the visible market rows with the store's markup already applied to the sale price. */
export function StoreExportDialog({
  open,
  onOpenChange,
  rows,
  markup,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  rows: StoreProductRow[];
  markup: StoreMarkup;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <ExportForm rows={rows} markup={markup} onClose={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

function ExportForm({ rows, markup, onClose }: { rows: StoreProductRow[]; markup: StoreMarkup; onClose: () => void }) {
  const [format, setFormat] = useState<Format>("xlsx");
  const [filename, setFilename] = useState("Каталог с наценкой");
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(FIELDS.map((field) => field.key)));
  const [busy, setBusy] = useState(false);

  const selected = FIELDS.filter((field) => chosen.has(field.key));
  const table = buildStoreExportTable(
    rows,
    markup,
    selected.map((field) => field.key),
  );

  const exportNow = () => {
    const name = safeFilename(filename);
    if (format === "xlsx")
      downloadBytes(
        `${name}.xlsx`,
        toXlsx(table),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      );
    else if (format === "csv") downloadFile(`${name}.csv`, toCsv(table), "text/csv;charset=utf-8");
    else if (format === "md") downloadFile(`${name}.md`, toMarkdown(table), "text/markdown;charset=utf-8");
    else {
      setBusy(true);
      void exportStorePdf({
        title: name,
        rows: rows.slice(0, 1000).map((row) => ({
          name: row.product.name,
          brand: row.product.brand,
          supplier: row.best.supplierName,
          country: row.best.country ? countryName(row.best.country) : "",
          purchase: row.price,
          markup: priceWithMarkup(row.price, markup) - row.price,
          sale: priceWithMarkup(row.price, markup),
          stock: row.stock,
          sku: row.best.sku ?? "",
        })),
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
          Выгружаются найденные строки. Цена продажи уже включает наценку магазина {markup.kind === "percent" ? `${markup.value}%` : `${markup.value} ₽`}.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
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
          <div className="grid grid-cols-2 gap-1.5">
            {FIELDS.map((field) => (
              <label key={field.key} htmlFor={`store-export-${field.key}`} className="flex items-center gap-2 text-sm">
                <Checkbox
                  id={`store-export-${field.key}`}
                  checked={chosen.has(field.key)}
                  onCheckedChange={() =>
                    setChosen((previous) => {
                      const next = new Set(previous);
                      if (next.has(field.key)) next.delete(field.key);
                      else next.add(field.key);
                      return next;
                    })
                  }
                />
                {field.label}
              </label>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="store-export-name" className="text-xs">
            Имя файла
          </Label>
          <Input id="store-export-name" value={filename} onChange={(event) => setFilename(event.target.value)} />
        </div>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={exportNow} disabled={selected.length === 0 || rows.length === 0 || busy}>
          {busy ? "Собираем…" : "Экспортировать"}
        </Button>
      </DialogFooter>
    </>
  );
}
