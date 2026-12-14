"use client";

import { useEffect, useState } from "react";

import { Loader2 } from "lucide-react";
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
 * Importing price lists: pick one or several Excel/CSV files and leave a comment. The supplier is the account
 * itself — it works with first-tier vendors directly — so no source has to be named.
 */
export function UploadDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations("prices");
  const common = useTranslations("common");
  const load = usePricesStore((state) => state.load);
  const importFiles = usePricesStore((state) => state.importFiles);
  const [entries, setEntries] = useState<ImportEntry[]>([]);
  const [progress, setProgress] = useState<Record<string, number> | null>(null);
  const pending = progress !== null;
  const shares = Object.values(progress ?? {});
  const overall = shares.length > 0 ? shares.reduce((sum, share) => sum + share, 0) / entries.length : 0;

  useEffect(() => {
    if (open) void load().catch(() => undefined);
  }, [open, load]);

  const close = () => {
    if (pending) return;
    setEntries([]);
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
        comment: "",
      })),
    ]);
  };

  const submit = () => {
    if (entries.length === 0 || pending) return;
    setProgress({});
    void importFiles(entries, (key, share) => setProgress((current) => ({ ...current, [key]: share })))
      .then(
        () => {
          toast.success(t("uploadDialog.imported"));
          setProgress(null);
          close();
        },
        (error: unknown) =>
          toast.error(t("uploadDialog.failed"), {
            description: error instanceof Error ? error.message : String(error),
          }),
      )
      .finally(() => setProgress(null));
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
                  progress={progress?.[entry.key] ?? (pending ? 0 : null)}
                  onChange={(next) =>
                    setEntries((previous) => previous.map((item) => (item.key === next.key ? next : item)))
                  }
                  onRemove={() => setEntries((previous) => previous.filter((item) => item.key !== entry.key))}
                />
              ))}
            </ul>
          ) : null}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={close} disabled={pending}>
            {common("actions.cancel")}
          </Button>
          <Button type="button" onClick={submit} disabled={entries.length === 0 || pending} aria-busy={pending}>
            {pending ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
            {pending
              ? t("uploadDialog.uploading", { percent: Math.round(overall * 100) })
              : t("uploadDialog.confirm", { count: entries.length })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
