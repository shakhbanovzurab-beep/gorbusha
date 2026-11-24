"use client";

import type { ReactNode } from "react";

import {
  Archive,
  AtSign,
  Flag,
  FlagOff,
  Mail as MailIcon,
  MailOpen,
  PanelRightOpen,
  Pin,
  PinOff,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { useTranslations } from "use-intl";

import { contextKit, type MenuKit } from "@/components/menu-kit";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";

import type { Mail } from "../domain/mail";
import { mailActions } from "../model/mail-store";
import { useMailCommands } from "../model/use-mail-actions";
import { useMailWords } from "./use-mail-words";

/** Everything you can do to a message, for either the right-click menu or the inbox's "more" menu. */
export function MailMenuItems({ kit: K, mail, onOpen }: { kit: MenuKit; mail: Mail; onOpen?: () => void }) {
  const t = useTranslations("mail.menu");
  const common = useTranslations("common");
  const words = useMailWords();
  const commands = useMailCommands();

  return (
    <>
      <K.Group>
        {onOpen ? (
          <K.Item onSelect={onOpen}>
            <PanelRightOpen className="rtl:-scale-x-100" />
            {common("actions.open")}
          </K.Item>
        ) : null}
        <K.Item onSelect={() => void commands.setRead(mail, !mail.isRead)}>
          {mail.isRead ? <MailIcon /> : <MailOpen />}
          {mail.isRead ? t("markUnread") : t("markRead")}
        </K.Item>
        <K.Item onSelect={() => mailActions.togglePinned(mail.id)}>
          {mail.isPinned ? <PinOff /> : <Pin />}
          {mail.isPinned ? t("unpin") : t("pin")}
        </K.Item>
        <K.Item onSelect={() => mailActions.togglePriority(mail.id)}>
          {mail.isPriority ? <FlagOff /> : <Flag />}
          {mail.isPriority ? t("removePriority") : t("markPriority")}
        </K.Item>
        <K.Item onSelect={() => mailActions.copySender(mail, words)}>
          <AtSign />
          {t("copySender")}
        </K.Item>
      </K.Group>
      <K.Separator />
      <K.Group>
        <K.Item onSelect={() => void commands.archive(mail)}>
          <Archive />
          {t("archive")}
        </K.Item>
        <K.Item onSelect={() => void commands.spam(mail)}>
          <ShieldAlert />
          {t("spam")}
        </K.Item>
        <K.Item variant="destructive" onSelect={() => void commands.trash(mail)}>
          <Trash2 />
          {t("trash")}
        </K.Item>
      </K.Group>
    </>
  );
}

/** Right-click (or long-press) a message in the list for its actions. */
export function MailContextMenu({ mail, onOpen, children }: { mail: Mail; onOpen: () => void; children: ReactNode }) {
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-56">
        <MailMenuItems kit={contextKit} mail={mail} onOpen={onOpen} />
      </ContextMenuContent>
    </ContextMenu>
  );
}
