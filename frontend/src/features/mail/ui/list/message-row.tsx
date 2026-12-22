"use client";

import { cn } from "cn";
import { Star } from "lucide-react";
import { useTranslations } from "use-intl";

import { Checkbox } from "@/components/ui/checkbox";

import type { MailMessage } from "../../domain/types";
import { mailRoute, useIsSelected, useOpenId } from "../../model/mail-route";
import { useMailActions } from "../../model/use-mail-actions";
import { SenderAvatar } from "../sender-avatar";
import { RowMenu } from "./row-menu";
import { RowSummary } from "./row-summary";

/** Одно письмо (или цепочка) списка: выбор, звезда «важное» и открытие по нажатию. */
export function MessageRow({ message }: { message: MailMessage }) {
  const t = useTranslations("mail.list");
  const selected = useIsSelected(message.id);
  const open = useOpenId() === message.id;
  const actions = useMailActions();

  return (
    <RowMenu message={message}>
      <div
        className={cn(
          "group relative flex cursor-pointer items-start gap-2 border-b px-2 py-2.5 transition-colors hover:bg-muted/60",
          open && "bg-muted",
          selected && "bg-primary/5",
        )}
      >
        <div className="flex flex-col items-center gap-1.5 pt-0.5 pointer-coarse:gap-4">
          <Checkbox
            checked={selected}
            onCheckedChange={() => mailRoute.toggle(message.id)}
            aria-label={t("select", { subject: message.subject || t("noSubject") })}
          />
          <button
            type="button"
            onClick={() => void actions.star([message.id], !message.starred)}
            aria-label={message.starred ? t("unstar") : t("star")}
            aria-pressed={message.starred}
            className="relative rounded-sm text-muted-foreground after:absolute after:-inset-2 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
          >
            <Star className={cn("size-4", message.starred && "fill-amber-400 text-amber-500")} />
          </button>
        </div>
        <button
          type="button"
          className="flex min-w-0 flex-1 items-start gap-2.5 text-start focus-visible:outline-none"
          onClick={() => mailRoute.open(message.id)}
        >
          <SenderAvatar name={message.from_name} address={message.from_address} />
          <RowSummary message={message} />
        </button>
      </div>
    </RowMenu>
  );
}
