"use client";

import { FileSpreadsheet, X } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatBytes } from "@/i18n/format-units";

import type { ImportEntry } from "../domain/contracts";

interface UploadFileRowProps {
  entry: ImportEntry;
  onChange: (entry: ImportEntry) => void;
  onRemove: () => void;
}

/** One picked file: its name and size, and an optional comment. The account is the source. */
export function UploadFileRow({ entry, onChange, onRemove }: UploadFileRowProps) {
  const t = useTranslations("prices");
  const locale = useLocale();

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

      <div className="mt-3 flex flex-col gap-1.5">
        <Label htmlFor={`import-comment-${entry.key}`} className="text-xs">
          {t("uploadDialog.comment")}
        </Label>
        <Input
          id={`import-comment-${entry.key}`}
          value={entry.comment}
          onChange={(event) => onChange({ ...entry, comment: event.target.value })}
          placeholder={t("uploadDialog.commentPlaceholder")}
        />
      </div>
    </li>
  );
}
