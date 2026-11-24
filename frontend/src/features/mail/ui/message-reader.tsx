"use client";

import { Archive, Download, Paperclip, Reply, Star, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import type { MailDetail, MailInsight } from "../domain/contract";
import { LeoMailInsight } from "./leo-mail-insight";

export function MessageReader({
  message,
  onReply,
  onStar,
  onDownload,
  onArchive,
  onTrash,
  insight,
  onDraft,
}: {
  message: MailDetail;
  onReply: (message: MailDetail) => void;
  onStar: (message: MailDetail) => void;
  onDownload: (attachmentId: string) => void;
  onArchive: (message: MailDetail) => void;
  onTrash: (message: MailDetail) => void;
  insight: MailInsight | null;
  onDraft: (text: string) => void;
}) {
  const t = useTranslations("mail");
  return (
    <article className="flex h-full flex-col">
      <header className="flex flex-col gap-2 border-b p-4">
        <h2 className="font-semibold text-lg">{message.subject || "—"}</h2>
        <p className="text-muted-foreground text-sm">
          {message.from_name ? `${message.from_name} <${message.from_address}>` : message.from_address}
        </p>
        <p className="text-muted-foreground text-xs">
          {message.to.map((item) => item.address).join(", ")}
          {message.cc.length > 0 ? ` · ${message.cc.map((item) => item.address).join(", ")}` : ""}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => onReply(message)}>
            <Reply data-icon="inline-start" />
            {t("toolbar.reply")}
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={() => onStar(message)} aria-label={t("menu.pin")}>
            <Star className={message.starred ? "fill-current" : undefined} />
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={() => onArchive(message)} aria-label={t("menu.archive")}>
            <Archive />
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={() => onTrash(message)} aria-label={t("menu.trash")}>
            <Trash2 />
          </Button>
        </div>
      </header>
      {insight ? (
        <div className="border-b p-3">
          <LeoMailInsight insight={insight} onDraft={onDraft} />
        </div>
      ) : null}
      <div className="min-h-0 flex-1 overflow-auto p-4">
        {message.body_html ? (
          <iframe
            title={message.subject || "mail"}
            sandbox=""
            srcDoc={message.body_html}
            className="h-full min-h-96 w-full border-0"
          />
        ) : (
          <pre className="whitespace-pre-wrap font-sans text-sm">{message.body_text}</pre>
        )}
      </div>
      {message.attachments.length > 0 ? (
        <footer className="border-t p-4">
          <p className="mb-2 flex items-center gap-1 text-muted-foreground text-xs">
            <Paperclip className="size-3.5" />
            {message.attachments.length}
          </p>
          <ul className="flex flex-wrap gap-2">
            {message.attachments.map((item) => (
              <li key={item.id}>
                <Button variant="outline" size="sm" onClick={() => onDownload(item.id)}>
                  <Download data-icon="inline-start" />
                  <span className="max-w-48 truncate">{item.filename}</span>
                </Button>
              </li>
            ))}
          </ul>
        </footer>
      ) : null}
    </article>
  );
}
