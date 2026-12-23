"use client";

import { cn } from "cn";
import { Paperclip } from "lucide-react";
import { useTranslations } from "use-intl";

import { LeoOrb } from "@/components/brand/leo-orb";
import { Badge } from "@/components/ui/badge";

import { displayName } from "../../domain/people";
import { LABEL_DOT } from "../../domain/places";
import type { LabelColor, MailMessage } from "../../domain/types";
import { useLabels } from "../../model/queries";
import { useMailDates } from "../use-mail-dates";

/** Текст строки: отправитель, тема, метки и начало письма; непрочитанное — жирным и с точкой. */
export function RowSummary({ message }: { message: MailMessage }) {
  const t = useTranslations("mail.list");
  const labels = useLabels();
  const { listDate } = useMailDates();
  const unread = !message.seen || message.thread_unread > 0;
  const own = new Set(message.labels);
  const tags = (labels.data ?? []).filter((label) => own.has(label.id));

  return (
    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
      <div className="flex items-center gap-1.5">
        {unread ? (
          <span className="flex shrink-0">
            <span className="size-2 rounded-full bg-primary" aria-hidden />
            <span className="sr-only">{t("unread")}</span>
          </span>
        ) : null}
        <span dir="auto" className={cn("truncate text-sm", unread ? "font-semibold" : "text-foreground/80")}>
          {displayName(message.from_name, message.from_address)}
        </span>
        {message.thread_size > 1 ? (
          <Badge variant="outline" className="h-4 px-1 text-[10px] tabular-nums">
            {message.thread_size}
          </Badge>
        ) : null}
        <span className="ms-auto shrink-0 text-muted-foreground text-xs">{listDate(message.sent_at).text}</span>
      </div>
      <div className="flex items-center gap-1.5">
        {message.triage === "needs_you" ? (
          <span className="flex shrink-0">
            <LeoOrb className="size-3.5" />
            <span className="sr-only">{t("needsYou")}</span>
          </span>
        ) : null}
        <span dir="auto" className={cn("truncate text-sm", unread ? "font-medium" : "text-muted-foreground")}>
          {message.subject || t("noSubject")}
        </span>
        {message.has_attachments ? (
          <span className="flex shrink-0">
            <Paperclip className="size-3.5 text-muted-foreground" aria-hidden />
            <span className="sr-only">{t("hasFiles")}</span>
          </span>
        ) : null}
      </div>
      <div className="flex min-w-0 items-center gap-1.5 overflow-hidden">
        {tags.map((label) => (
          <span
            key={label.id}
            className="flex shrink-0 items-center gap-1 text-muted-foreground text-xs max-md:nth-[n+3]:hidden"
          >
            <span className={cn("size-2 rounded-full", LABEL_DOT[label.color as LabelColor])} />
            <span dir="auto" className="max-w-24 truncate">
              {label.name}
            </span>
          </span>
        ))}
        <span dir="auto" className="min-w-0 flex-1 truncate text-muted-foreground text-xs">
          {message.snippet}
        </span>
      </div>
    </div>
  );
}
