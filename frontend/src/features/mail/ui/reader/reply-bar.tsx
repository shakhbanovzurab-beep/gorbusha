"use client";

import { Reply } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { draftFor } from "../../domain/compose";
import type { MailDetail } from "../../domain/types";
import { useMailbox } from "../../model/queries";
import { openDraft } from "../../model/use-draft-sync";
import { ReplyModesMenu } from "../leo/reply-modes-menu";
import { useMailDates } from "../use-mail-dates";

/** Под письмом: «Ответить на письмо…» открывает редактор, Leo пишет ответ в выбранном стиле — черновиком. */
export function ReplyBar({ message }: { message: MailDetail }) {
  const t = useTranslations("mail.reader");
  const mailbox = useMailbox();
  const { timestamp } = useMailDates();
  const header = (item: MailDetail) =>
    t("quoteHeader", { date: timestamp(item.sent_at), sender: `${item.from_name} <${item.from_address}>` });

  const reply = () =>
    openDraft(draftFor("reply", message, mailbox.data?.address ?? "", header)).catch(() =>
      toast.error(t("composeFailed")),
    );

  return (
    <div className="flex items-center gap-2 border-t bg-background px-4 py-2.5 pe-16">
      <Button variant="secondary" className="flex-1 justify-start text-muted-foreground" onClick={reply}>
        <Reply data-icon="inline-start" className="rtl:-scale-x-100" />
        {t("replyPlaceholder")}
      </Button>
      <ReplyModesMenu message={message} header={header} />
    </div>
  );
}
