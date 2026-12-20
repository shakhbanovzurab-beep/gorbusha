"use client";

import { MailPlus } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { emptyDraft } from "../../domain/compose";
import type { MailContact } from "../../domain/types";
import { mailRoute } from "../../model/mail-route";
import { openDraft } from "../../model/use-draft-sync";
import { SenderAvatar } from "../sender-avatar";

/** Человек из переписки: нажатие показывает его письма, кнопка — новое письмо ему. */
export function ContactRow({ contact }: { contact: MailContact }) {
  const t = useTranslations("mailPanels.contacts");
  const toasts = useTranslations("mail.toasts");
  const shown = contact.name || t("noName");
  const write = () =>
    openDraft({ ...emptyDraft(), to: [contact.address] }).catch(() => toast.error(toasts("actionFailed")));
  return (
    <li className="group flex items-center gap-1 rounded-lg pe-1 hover:bg-muted">
      <button
        type="button"
        className="flex min-w-0 flex-1 items-center gap-3 rounded-lg px-3 py-2 text-start focus-visible:outline-2 focus-visible:outline-ring"
        onClick={() => {
          mailRoute.go({ kind: "view", view: "all" });
          mailRoute.filter({ sender: contact.address });
        }}
        title={t("showMail", { name: shown })}
      >
        <SenderAvatar name={contact.name} address={contact.address} className="size-10" />
        <span className="flex min-w-0 flex-col">
          <span dir="auto" className={contact.name ? "truncate font-medium" : "truncate text-muted-foreground"}>
            {shown}
          </span>
          <span className="truncate text-muted-foreground text-sm">{contact.address}</span>
        </span>
      </button>
      <Button
        variant="ghost"
        size="icon-sm"
        className="opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 pointer-coarse:opacity-100"
        onClick={write}
        aria-label={t("write", { name: shown })}
        title={t("write", { name: shown })}
      >
        <MailPlus />
      </Button>
    </li>
  );
}
