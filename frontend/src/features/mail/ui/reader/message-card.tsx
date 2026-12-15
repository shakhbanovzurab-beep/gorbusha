"use client";

import { useState } from "react";

import { cn } from "cn";
import { Forward, Reply, ReplyAll } from "lucide-react";
import { toast } from "sonner";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { draftFor } from "../../domain/compose";
import { displayName } from "../../domain/people";
import type { MailDetail } from "../../domain/types";
import { useMailbox } from "../../model/queries";
import { openDraft } from "../../model/use-draft-sync";
import { SenderAvatar } from "../sender-avatar";
import { useMailDates } from "../use-mail-dates";
import { AttachmentsList } from "./attachments-list";
import { MailFrame } from "./mail-frame";

/** Письмо цепочки: свёрнутое — одна строка, раскрытое — получатели, текст, файлы и ответ. */
export function MessageCard({ message, defaultOpen }: { message: MailDetail; defaultOpen: boolean }) {
  const t = useTranslations("mail.reader");
  const format = useFormatter();
  const mailbox = useMailbox();
  const { timestamp } = useMailDates();
  const [open, setOpen] = useState(defaultOpen);
  const self = mailbox.data?.address ?? "";

  const reply = (mode: "reply" | "reply_all" | "forward") => {
    const header = (item: MailDetail) =>
      t("quoteHeader", { date: timestamp(item.sent_at), sender: `${item.from_name} <${item.from_address}>` });
    openDraft(draftFor(mode, message, self, header)).catch(() => toast.error(t("composeFailed")));
  };
  const names = (items: { name: string; address: string }[]) =>
    format.list(items.map((item) => displayName(item.name, item.address)));

  return (
    <article className={cn("rounded-xl border bg-card", open ? "shadow-xs" : "hover:bg-muted/40")}>
      <header className="flex items-start gap-3 p-3">
        <SenderAvatar name={message.from_name} address={message.from_address} />
        <button
          type="button"
          className="min-w-0 flex-1 text-start"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          aria-label={open ? t("collapse") : t("expand")}
        >
          <div className="flex flex-wrap items-baseline gap-x-2">
            <span dir="auto" className="font-semibold text-sm">
              {displayName(message.from_name, message.from_address)}
            </span>
            <span className="text-muted-foreground text-xs" dir="ltr">
              {message.from_address}
            </span>
            <span className="ms-auto text-muted-foreground text-xs">{timestamp(message.sent_at)}</span>
          </div>
          {open ? (
            <div className="text-muted-foreground text-xs">
              {t("to", { list: names(message.to) })}
              {message.cc.length > 0 ? ` · ${t("cc", { list: names(message.cc) })}` : null}
            </div>
          ) : (
            <p dir="auto" className="line-clamp-1 text-muted-foreground text-sm">
              {message.snippet}
            </p>
          )}
        </button>
        {open ? (
          <div className="flex shrink-0 items-center">
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => reply("reply")}
              aria-label={t("reply")}
              title={t("reply")}
            >
              <Reply className="rtl:-scale-x-100" />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => reply("reply_all")}
              aria-label={t("replyAll")}
              title={t("replyAll")}
            >
              <ReplyAll className="rtl:-scale-x-100" />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => reply("forward")}
              aria-label={t("forward")}
              title={t("forward")}
            >
              <Forward className="rtl:-scale-x-100" />
            </Button>
          </div>
        ) : null}
      </header>
      {open ? (
        <div className="flex flex-col gap-3 px-3 pb-3 sm:ps-15">
          <MailFrame message={message} />
          <AttachmentsList message={message} />
        </div>
      ) : null}
    </article>
  );
}
