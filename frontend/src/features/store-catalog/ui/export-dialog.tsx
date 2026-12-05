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
  downloadBytes,
  downloadFile,
  type ExportTable,
  printTable,
  safeFilename,
  toCsv,
  toMarkdown,
} from "@/features/prices/domain/export";
import { toXlsx } from "@/features/prices/domain/xlsx";
import { CATEGORY_LABELS, money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import { priceWithMarkup, type StoreMarkup } from "../domain/markup";
import type { StoreProductRow } from "../model/products";

type Format = "xlsx" | "csv" | "md" | "pdf";

const FORMATS: { key: Format; label: string; icon: typeof FileText }[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

const FIELDS = [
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
] as const;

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

  const selected = FIELDS.filter((field) => chosen.has(field.key));
  const table: ExportTable = {
    headers: selected.map((field) => field.label),
    rows: rows.map((row) =>
      selected.map((field) => {
        switch (field.key) {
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
    else printTable(table, name);
    toast.success(format === "pdf" ? "Открылась печать — сохраните как PDF" : "Файл сформирован");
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
        <Button type="button" onClick={exportNow} disabled={selected.length === 0 || rows.length === 0}>
          Экспортировать
        </Button>
      </DialogFooter>
    </>
  );
}
