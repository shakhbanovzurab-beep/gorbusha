"use client";

import { useState } from "react";

import { FileSpreadsheet, Loader2, X } from "lucide-react";
import { toast } from "sonner";
import { useLocale, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatBytes } from "@/i18n/format-units";

import type { ImportEntry, Supplier } from "../domain/contracts";

const NEW_SUPPLIER = "new-supplier";

interface UploadFileRowProps {
  entry: ImportEntry;
  suppliers: Supplier[];
  /** Show the supplier field as wrong: the person tried to import without naming one. */
  invalid: boolean;
  onChange: (entry: ImportEntry) => void;
  onRemove: () => void;
  onCreateSupplier: (name: string) => Promise<Supplier>;
}

/** One picked file: its name and size, the supplier it came from, and an optional comment. */
export function UploadFileRow({ entry, suppliers, invalid, onChange, onRemove, onCreateSupplier }: UploadFileRowProps) {
  const t = useTranslations("prices");
  const common = useTranslations("common");
  const locale = useLocale();
  const [creating, setCreating] = useState(false);
  const [typed, setTyped] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const addSupplier = () => {
    const name = typed.trim();
    if (!name || saving) return;
    setSaving(true);
    setError(null);
    void onCreateSupplier(name)
      .then((supplier) => {
        onChange({ ...entry, supplier_id: supplier.id });
        setTyped("");
        setCreating(false);
      })
      .catch((reason: unknown) => {
        const message = reason instanceof Error ? reason.message : String(reason);
        setError(message);
        toast.error(t("uploadDialog.supplierFailed"), { description: message });
      })
      .finally(() => setSaving(false));
  };

  return (
    <li className="rounded-lg border bg-background p-3">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted">
          <FileSpreadsheet className="size-4 text-muted-foreground" aria-hidden="true" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate font-medium text-sm">{entry.name}</span>
          <span className="text-muted-foreground text-xs tabular-nums">{formatBytes(locale, entry.size)}</span>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={onRemove}
          aria-label={t("uploadDialog.remove")}
          title={t("uploadDialog.remove")}
        >
          <X />
        </Button>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">{t("uploadDialog.supplier")}</Label>
          {creating ? (
            <div className="flex items-center gap-1.5">
              <Input
                autoFocus
                value={typed}
                onChange={(event) => setTyped(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    addSupplier();
                  }
                }}
                placeholder={t("uploadDialog.supplierNamePlaceholder")}
                aria-label={t("uploadDialog.supplierName")}
              />
              <Button type="button" size="sm" onClick={addSupplier} disabled={typed.trim().length === 0 || saving}>
                {saving ? <Loader2 className="animate-spin" /> : null}
                {t("uploadDialog.addSupplier")}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={() => setCreating(false)}
                aria-label={common("actions.cancel")}
              >
                <X />
              </Button>
            </div>
          ) : (
            <Select
              value={entry.supplier_id ?? ""}
              onValueChange={(value) => {
                if (value === NEW_SUPPLIER) {
                  setCreating(true);
                  return;
                }
                onChange({ ...entry, supplier_id: value });
              }}
            >
              <SelectTrigger className="w-full" aria-invalid={invalid || undefined}>
                <SelectValue placeholder={t("uploadDialog.supplierPlaceholder")} />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {suppliers.map((supplier) => (
                    <SelectItem key={supplier.id} value={supplier.id}>
                      {supplier.name}
                    </SelectItem>
                  ))}
                </SelectGroup>
                <SelectSeparator />
                <SelectItem value={NEW_SUPPLIER}>{t("uploadDialog.newSupplier")}</SelectItem>
              </SelectContent>
            </Select>
          )}
          {error ? <p className="text-destructive text-xs">{error}</p> : null}
        </div>

        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">{t("uploadDialog.comment")}</Label>
          <Input
            value={entry.comment}
            onChange={(event) => onChange({ ...entry, comment: event.target.value })}
            placeholder={t("uploadDialog.commentPlaceholder")}
          />
        </div>
      </div>
    </li>
  );
}
