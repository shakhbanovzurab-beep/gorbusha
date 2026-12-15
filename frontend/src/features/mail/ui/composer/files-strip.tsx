"use client";

import { FileWarning, Paperclip, X } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";
import { useShallow } from "zustand/react/shallow";

import { Progress } from "@/components/ui/progress";
import { formatBytes } from "@/i18n/format-units";

import { composer, useComposer } from "../../model/composer-store";
import { FILES_LIMIT, useAttachments } from "../../model/use-attachments";

/** Файлы письма: загружаемые — с прогрессом, загруженные — с именем, форматом, размером и кнопкой «убрать». */
export function FilesStrip() {
  const t = useTranslations("mailCompose.compose");
  const locale = useLocale();
  const files = useComposer(useShallow((state) => state.files.filter((file) => !file.inline)));
  const uploads = useComposer((state) => state.uploads);
  const { detach } = useAttachments();
  const total = useComposer((state) => state.files.reduce((sum, file) => sum + file.size_bytes, 0));
  if (files.length === 0 && uploads.length === 0) return null;

  return (
    <div className="flex flex-col gap-1.5 border-t px-3 py-2">
      <ul className="flex flex-wrap gap-1.5">
        {uploads.map((upload) => (
          <li key={upload.key} className="flex w-52 flex-col gap-1 rounded-md border px-2 py-1.5 text-xs">
            <span className="flex items-center gap-1.5">
              {upload.failed ? (
                <FileWarning className="size-3.5 text-destructive" aria-hidden />
              ) : (
                <Paperclip className="size-3.5" aria-hidden />
              )}
              <span dir="auto" className="truncate">
                {upload.name}
              </span>
              {upload.failed ? (
                <button
                  type="button"
                  className="ms-auto"
                  onClick={() => composer.uploaded(upload.key)}
                  aria-label={t("dismiss")}
                >
                  <X className="size-3" />
                </button>
              ) : null}
            </span>
            {upload.failed ? (
              <span className="text-destructive">{t("uploadError")}</span>
            ) : (
              <Progress
                value={(upload.sent / Math.max(upload.size, 1)) * 100}
                aria-label={t("uploading", { name: upload.name })}
              />
            )}
          </li>
        ))}
        {files.map((file) => (
          <li
            key={file.id}
            className="flex max-w-60 items-center gap-1.5 rounded-md border bg-muted/40 py-1 ps-2 pe-1 text-xs"
          >
            <Paperclip className="size-3.5 shrink-0" aria-hidden />
            <span dir="auto" className="truncate" title={file.filename}>
              {file.filename}
            </span>
            <span className="shrink-0 text-muted-foreground">{formatBytes(locale, file.size_bytes)}</span>
            <button
              type="button"
              onClick={() => void detach(file.id)}
              aria-label={t("removeAttachment", { name: file.filename })}
              className="rounded-sm p-0.5 hover:bg-muted"
            >
              <X className="size-3" />
            </button>
          </li>
        ))}
      </ul>
      <span className="text-muted-foreground text-xs">
        {t("filesTotal", { used: formatBytes(locale, total), limit: formatBytes(locale, FILES_LIMIT) })}
      </span>
    </div>
  );
}
