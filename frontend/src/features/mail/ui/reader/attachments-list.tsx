"use client";

import { useState } from "react";

import { Download, File, FileImage, FileText } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { LeoOrb } from "@/components/brand/leo-orb";
import { Button } from "@/components/ui/button";
import { formatBytes } from "@/i18n/format-units";

import type { MailAttachment, MailDetail } from "../../domain/types";
import { useMailActions } from "../../model/use-mail-actions";
import { DocumentAnalysisDialog } from "../leo/document-analysis-dialog";

const READABLE = /pdf|word|officedocument|rtf|text\/|csv|excel|spreadsheet|presentation/;

function iconOf(type: string) {
  if (type.startsWith("image/")) return FileImage;
  return READABLE.test(type) ? FileText : File;
}

/** Файлы письма: имя, формат, размер, скачивание и разбор документа Leo. Картинки внутри текста здесь не повторяются. */
export function AttachmentsList({ message }: { message: MailDetail }) {
  const t = useTranslations("mail.reader");
  const locale = useLocale();
  const actions = useMailActions();
  const [analysing, setAnalysing] = useState<MailAttachment | null>(null);
  const files = message.attachments.filter((item) => !item.inline);
  if (files.length === 0) return null;

  return (
    <section aria-label={t("attachments", { count: files.length })} className="flex flex-col gap-2">
      <h3 className="text-muted-foreground text-xs">{t("attachments", { count: files.length })}</h3>
      <ul className="flex flex-wrap gap-2">
        {files.map((file) => {
          const Icon = iconOf(file.content_type);
          return (
            <li
              key={file.id}
              className="flex max-w-72 items-center gap-2 rounded-lg border bg-background py-1.5 ps-2.5 pe-1"
            >
              <Icon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
              <div className="flex min-w-0 flex-col">
                <span dir="auto" className="truncate text-sm" title={file.filename}>
                  {file.filename}
                </span>
                <span className="text-muted-foreground text-xs">
                  {(file.filename.split(".").pop() ?? "").toUpperCase()} · {formatBytes(locale, file.size_bytes)}
                </span>
              </div>
              {READABLE.test(file.content_type) ? (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => setAnalysing(file)}
                  aria-label={t("analyse", { name: file.filename })}
                  title={t("analyse", { name: file.filename })}
                >
                  <LeoOrb className="size-4" />
                </Button>
              ) : null}
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => void actions.download(file.id)}
                aria-label={t("download", { name: file.filename })}
                title={t("download", { name: file.filename })}
              >
                <Download />
              </Button>
            </li>
          );
        })}
      </ul>
      <DocumentAnalysisDialog file={analysing} onClose={() => setAnalysing(null)} />
    </section>
  );
}
