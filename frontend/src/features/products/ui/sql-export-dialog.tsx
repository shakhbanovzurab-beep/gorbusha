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
import {
  downloadFile,
  type ExportTable,
  printTable,
  safeFilename,
  toCsv,
  toExcelHtml,
  toMarkdown,
} from "@/features/prices/domain/export";
import type { SqlRow } from "@/features/prices/domain/sql";

type Format = "xlsx" | "csv" | "md" | "pdf";

const FORMATS: { key: Format; label: string; icon: typeof FileText }[] = [
  { key: "xlsx", label: "Excel", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", icon: FileText },
  { key: "md", label: "Markdown", icon: FileDown },
  { key: "pdf", label: "PDF", icon: Printer },
];

interface SqlExportDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  columns: string[];
  rows: SqlRow[];
}

/** The form mounts on every open, so the chosen columns always match the latest query result. */
function SqlExportForm({ columns, rows, onClose }: { columns: string[]; rows: SqlRow[]; onClose: () => void }) {
  const [format, setFormat] = useState<Format>("xlsx");
  const [filename, setFilename] = useState("SQL-результат");
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(columns));

  const selected = columns.filter((column) => chosen.has(column));

  const exportNow = () => {
    const table: ExportTable = {
      headers: selected,
      rows: rows.map((row) => selected.map((column) => row[column] ?? "")),
    };
    const name = safeFilename(filename);
    if (format === "xlsx") downloadFile(`${name}.xls`, toExcelHtml(table, name), "application/vnd.ms-excel");
    else if (format === "csv") downloadFile(`${name}.csv`, toCsv(table), "text/csv;charset=utf-8");
    else if (format === "md") downloadFile(`${name}.md`, toMarkdown(table), "text/markdown;charset=utf-8");
    else printTable(table, name);
    toast.success(format === "pdf" ? "Открылась печать — сохраните как PDF" : "Файл сформирован");
    onClose();
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>Экспорт результата</DialogTitle>
        <DialogDescription>Выгружаются строки, которые вернул последний запрос.</DialogDescription>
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
          <Label className="text-xs">Колонки</Label>
          <div className="grid grid-cols-2 gap-1.5">
            {columns.map((column) => (
              <label
                key={column}
                htmlFor={`sql-column-${column}`}
                className="flex items-center gap-2 font-mono text-xs"
              >
                <Checkbox
                  id={`sql-column-${column}`}
                  checked={chosen.has(column)}
                  onCheckedChange={() =>
                    setChosen((previous) => {
                      const next = new Set(previous);
                      if (next.has(column)) next.delete(column);
                      else next.add(column);
                      return next;
                    })
                  }
                />
                {column}
              </label>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="sql-export-name" className="text-xs">
            Имя файла
          </Label>
          <Input id="sql-export-name" value={filename} onChange={(event) => setFilename(event.target.value)} />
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

/** Exports the rows the query returned, in the same formats as the catalogue. */
export function SqlExportDialog({ open, onOpenChange, columns, rows }: SqlExportDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-md">
        <SqlExportForm columns={columns} rows={rows} onClose={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}
