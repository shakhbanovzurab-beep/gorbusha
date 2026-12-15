"use client";

import { cn } from "cn";
import { AlertTriangle } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";

import { displayName } from "../../domain/people";
import { urgencyOf } from "../../domain/reading-codes";
import type { MailWaiting } from "../../domain/types";
import { mailRoute, useOpenId } from "../../model/mail-route";
import { AttentionActions } from "../leo/attention-actions";
import { SenderAvatar } from "../sender-avatar";
import { useMailDates } from "../use-mail-dates";

const URGENCY_BAR: Record<string, string> = {
  high: "before:bg-destructive",
  medium: "before:bg-amber-500",
  low: "before:bg-primary/40",
};

/** Карточка «Ждут вас»: от кого, почему здесь, что сделать, к какому сроку, чем грозит промедление. */
export function WaitingCard({ item }: { item: MailWaiting }) {
  const t = useTranslations("mailAssist.leo");
  const open = useOpenId() === item.message.id;
  const { listDate, replyBy } = useMailDates();
  const { message, reading } = item;
  const due = reading.reply_by ? replyBy(reading.reply_by) : null;

  return (
    <article
      className={cn(
        "relative flex flex-col gap-2 overflow-hidden rounded-xl border bg-card p-3 ps-4 shadow-xs",
        "before:absolute before:inset-y-0 before:start-0 before:w-1",
        URGENCY_BAR[reading.urgency ?? "low"],
        open && "ring-2 ring-primary/40",
      )}
    >
      <button type="button" className="flex items-start gap-3 text-start" onClick={() => mailRoute.open(message.id)}>
        <SenderAvatar name={message.from_name} address={message.from_address} className="size-8" />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <div className="flex items-center gap-2">
            <span dir="auto" className="truncate font-medium text-sm">
              {displayName(message.from_name, message.from_address)}
            </span>
            <span className="ms-auto shrink-0 text-muted-foreground text-xs">{listDate(message.sent_at).text}</span>
          </div>
          <span dir="auto" className="truncate text-sm">
            {message.subject}
          </span>
        </div>
      </button>
      <div className="flex flex-wrap gap-1.5">
        {reading.urgency ? <Badge variant="outline">{t(`urgency.${urgencyOf(reading.urgency)}`)}</Badge> : null}
        {due ? <Badge variant={due.isOverdue ? "destructive" : "secondary"}>{due.label}</Badge> : null}
        {reading.source === "rules" ? <Badge variant="outline">{t("byRules")}</Badge> : null}
      </div>
      {reading.action ? (
        <p dir="auto" className="font-medium text-sm">
          {reading.action}
        </p>
      ) : null}
      {reading.reason ? (
        <p dir="auto" className="text-muted-foreground text-sm">
          {reading.reason}
        </p>
      ) : null}
      {reading.consequence ? (
        <p dir="auto" className="flex items-start gap-1.5 text-muted-foreground text-xs">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          {reading.consequence}
        </p>
      ) : null}
      <AttentionActions reading={reading} />
    </article>
  );
}
