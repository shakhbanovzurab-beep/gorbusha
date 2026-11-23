"use client";

import { cn } from "cn";
import { Paperclip, Star } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import type { MailMessage } from "../domain/contract";

function who(message: MailMessage) {
  return message.from_name || message.from_address;
}

export function MessageList({
  messages,
  chosen,
  onChoose,
  loading,
}: {
  messages: MailMessage[];
  chosen: string | null;
  onChoose: (id: string) => void;
  loading: boolean;
}) {
  const t = useTranslations("mail");
  const format = useFormatter();
  if (loading) return <p className="p-4 text-muted-foreground text-sm">{t("inbox.refresh")}</p>;
  if (messages.length === 0) return <p className="p-4 text-muted-foreground text-sm">{t("inbox.noSelection")}</p>;
  return (
    <ul className="divide-y">
      {messages.map((message) => (
        <li key={message.id}>
          <button
            type="button"
            onClick={() => onChoose(message.id)}
            className={cn(
              "flex w-full flex-col gap-1 px-3 py-2.5 text-start transition-colors hover:bg-muted/50",
              chosen === message.id && "bg-muted/70",
              !message.seen && "font-medium",
            )}
          >
            <span className="flex items-center gap-2">
              <span className="min-w-0 flex-1 truncate text-sm">{who(message)}</span>
              {message.starred ? <Star className="size-3.5 fill-current" aria-hidden="true" /> : null}
              {message.has_attachments ? (
                <Paperclip className="size-3.5 text-muted-foreground" aria-hidden="true" />
              ) : null}
              <time className="shrink-0 text-muted-foreground text-xs">
                {format.dateTime(new Date(message.sent_at), { month: "short", day: "numeric" })}
              </time>
            </span>
            <span className="min-w-0 truncate text-sm">{message.subject || "—"}</span>
            <span className="line-clamp-1 text-muted-foreground text-xs">{message.snippet}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
