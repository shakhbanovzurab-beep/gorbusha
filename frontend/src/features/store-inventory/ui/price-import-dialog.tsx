"use client";

import { useState } from "react";

import { FileSpreadsheet, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { isPriceFile } from "@/features/prices/domain/contracts";
import { UploadDropzone } from "@/features/prices/ui/upload-dropzone";

import { type ImportMode, importPriceList } from "../model/price-import";
import { ImportModePicker } from "./import-mode-picker";
import { type ImportResult, ImportResults } from "./import-results";

interface ImportFile {
  key: string;
  file: File;
}

// Файлы импортируются строго по очереди: импорты одного магазина обновляют одни и те же
// артикулы, и параллельный запуск дал бы гонку. Ошибка файла не останавливает остальные.
function importOneByOne(files: ImportFile[], mode: ImportMode): Promise<ImportResult[]> {
  return files.reduce<Promise<ImportResult[]>>(
    (previous, item) =>
      previous.then((done) =>
        importPriceList(item.file, mode).then(
          (summary) => [...done, { key: item.key, name: item.file.name, summary }],
          (error: unknown) => [
            ...done,
            { key: item.key, name: item.file.name, error: error instanceof Error ? error.message : String(error) },
          ],
        ),
      ),
    Promise.resolve([]),
  );
}

/** Bulk-imports a supplier price list into «Мои товары» through the same S3 upload as /app. */
export function PriceImportDialog({
  open,
  onOpenChange,
  onImported,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImported: () => void;
}) {
  const [files, setFiles] = useState<ImportFile[]>([]);
  const [mode, setMode] = useState<ImportMode>("merge");
  const [pending, setPending] = useState(false);
  const [results, setResults] = useState<ImportResult[]>([]);
  const importLabel = mode === "replace" ? "Заменить" : "Импортировать";

  const close = () => {
    if (pending) return;
    setFiles([]);
    setResults([]);
    setMode("merge");
    onOpenChange(false);
  };

  const selectMode = (next: ImportMode) => {
    if (pending || next === mode) return;
    setMode(next);
    setFiles([]);
  };

  const addFiles = (incoming: File[]) => {
    const accepted = incoming.filter((file) => isPriceFile(file.name));
    if (accepted.length < incoming.length) {
      toast.error("Этот формат не поддерживается: загрузите Excel, CSV, PDF или документ");
    }
    if (accepted.length === 0) return;
    if (mode === "replace") {
      if (incoming.length > 1 || files.length > 0) {
        toast.error("В режиме замены можно загрузить только один файл");
      }
      setFiles([{ key: crypto.randomUUID(), file: accepted[0] }]);
      return;
    }
    setFiles((current) => [
      ...current,
      ...accepted
        .filter((file) => !current.some((item) => item.file.name === file.name && item.file.size === file.size))
        .map((file) => ({ key: crypto.randomUUID(), file })),
    ]);
  };

  const run = async () => {
    if (files.length === 0) return;
    setPending(true);
    const done = await importOneByOne(files, mode).finally(() => setPending(false));
    setResults(done);
    setFiles([]);
    onImported();
    const imported = done.reduce((sum, item) => sum + (item.summary?.created ?? 0) + (item.summary?.updated ?? 0), 0);
    const removed = done.reduce((sum, item) => sum + (item.summary?.removed ?? 0), 0);
    const failed = done.filter((item) => item.error).length;
    if (failed > 0) {
      toast.error("Часть файлов не импортирована", { description: `Ошибок: ${failed}` });
    } else {
      const description =
        removed > 0
          ? `Добавлено и обновлено: ${imported} · удалено: ${removed}`
          : `Товаров добавлено и обновлено: ${imported}`;
      toast.success("Импорт завершён", { description });
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? onOpenChange(next) : close())}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Импорт прайс-листа</DialogTitle>
          <DialogDescription>
            Загрузите файл XLSX, XLS или CSV. Платформа разберёт товары, артикулы, закупочные и розничные цены, остатки,
            поставщиков и категории.
          </DialogDescription>
        </DialogHeader>

        <ImportModePicker mode={mode} onChange={selectMode} disabled={pending} />
        <UploadDropzone onFiles={addFiles} />

        {files.length > 0 ? (
          <ul className="flex max-h-52 flex-col divide-y overflow-y-auto rounded-lg border">
            {files.map((item) => (
              <li key={item.key} className="flex items-center gap-2 px-3 py-2 text-sm">
                <FileSpreadsheet className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span className="min-w-0 flex-1 truncate">{item.file.name}</span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Убрать файл"
                  onClick={() => setFiles((current) => current.filter((file) => file.key !== item.key))}
                >
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        ) : null}

        <ImportResults results={results} />

        <DialogFooter className="sm:justify-between">
          <p className="text-muted-foreground text-xs">
            {mode === "replace"
              ? "Заменится список ручных товаров, категории сохранятся."
              : "Можно выбрать несколько файлов подряд."}
          </p>
          <div className="flex gap-2">
            <Button type="button" variant="outline" onClick={close} disabled={pending}>
              {results.length > 0 ? "Готово" : "Отмена"}
            </Button>
            {results.length === 0 ? (
              <Button type="button" onClick={() => void run()} disabled={pending || files.length === 0}>
                {pending ? "Импортируем…" : importLabel}
              </Button>
            ) : null}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
