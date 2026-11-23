"use client";

import { useEffect, useState } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import { type ImportEntry, isPriceFile } from "../domain/contracts";
import { usePricesStore } from "../model/prices-store";
import { UploadDropzone } from "./upload-dropzone";
import { UploadFileRow } from "./upload-file-row";

/**
 * Importing price lists: pick one or several Excel/CSV files, name the supplier each came from (or add a new
 * one there and then), and leave a comment. The batch is checked as a whole before it goes to the importer.
 */
export function UploadDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations("prices");
  const common = useTranslations("common");
  const suppliers = usePricesStore((state) => state.suppliers);
  const load = usePricesStore((state) => state.load);
  const addSupplier = usePricesStore((state) => state.addSupplier);
  const importFiles = usePricesStore((state) => state.importFiles);
  const [entries, setEntries] = useState<ImportEntry[]>([]);
  const [showErrors, setShowErrors] = useState(false);

  const missing = entries.some((entry) => entry.supplier_id === null);

  useEffect(() => {
    if (open) void load().catch(() => undefined);
  }, [open, load]);

  const close = () => {
    setEntries([]);
    setShowErrors(false);
    onOpenChange(false);
  };

  const addFiles = (files: File[]) => {
    const accepted = files.filter((file) => isPriceFile(file.name));
    if (accepted.length < files.length) toast.error(t("uploadDialog.invalidType"));
    if (accepted.length === 0) return;
    setEntries((previous) => [
      ...previous,
      ...accepted.map((file) => ({
        key: crypto.randomUUID(),
        name: file.name,
        size: file.size,
        file,
        supplier_id: null,
        comment: "",
      })),
    ]);
  };

  const submit = () => {
    if (entries.length === 0) return;
    if (missing) {
      setShowErrors(true);
      return;
    }
    void importFiles(entries).then(
      () => {
        toast.success(t("uploadDialog.imported"));
        close();
      },
      (error: unknown) => toast.error(t("uploadDialog.failed"), { description: String(error) }),
    );
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? onOpenChange(next) : close())}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("uploadDialog.title")}</DialogTitle>
          <DialogDescription>{t("uploadDialog.description")}</DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-3">
          <UploadDropzone onFiles={addFiles} />
          {entries.length > 0 ? (
            <ul className="flex max-h-[45vh] flex-col gap-2 overflow-y-auto pe-1">
              {entries.map((entry) => (
                <UploadFileRow
                  key={entry.key}
                  entry={entry}
                  suppliers={suppliers}
                  invalid={showErrors && entry.supplier_id === null}
                  onChange={(next) =>
                    setEntries((previous) => previous.map((item) => (item.key === next.key ? next : item)))
                  }
                  onRemove={() => setEntries((previous) => previous.filter((item) => item.key !== entry.key))}
                  onCreateSupplier={addSupplier}
                />
              ))}
            </ul>
          ) : null}
          {showErrors && missing ? (
            <p className="text-destructive text-xs">{t("uploadDialog.missingSupplier")}</p>
          ) : null}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={close}>
            {common("actions.cancel")}
          </Button>
          <Button type="button" onClick={submit} disabled={entries.length === 0}>
            {t("uploadDialog.confirm", { count: entries.length })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
