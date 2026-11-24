"use client";

import { EllipsisVertical, Forward, MailOpen, ReplyAll, ShieldAlert } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import { forwardCompose, replyAllCompose } from "../domain/compose";
import type { Mail } from "../domain/mail";
import { useMailboxAccount } from "../model/account-mail";
import { useCompose } from "../model/compose-store";
import { useMailCommands } from "../model/use-mail-actions";

/** The reader's more menu: reply all, forward, mark unread, spam. */
export function MailToolbarMore({ mail }: { mail: Mail | null }) {
  const t = useTranslations("mail");
  const compose = useCompose();
  const commands = useMailCommands();
  const mailbox = useMailboxAccount();

  return (
    <Tooltip>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={t("toolbar.more")} disabled={!mail}>
              <EllipsisVertical />
            </Button>
          </TooltipTrigger>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-52">
          <DropdownMenuGroup>
            <DropdownMenuItem
              onSelect={() => mail && compose.openCompose(replyAllCompose(mail, mailbox.data?.address ?? ""))}
            >
              <ReplyAll className="rtl:-scale-x-100" />
              {t("toolbar.replyAll")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => mail && compose.openCompose(forwardCompose(mail))}>
              <Forward className="rtl:-scale-x-100" />
              {t("toolbar.forward")}
            </DropdownMenuItem>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuGroup>
            <DropdownMenuItem onSelect={() => mail && void commands.setRead(mail, false)}>
              <MailOpen />
              {t("menu.markUnread")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => mail && void commands.spam(mail)}>
              <ShieldAlert />
              {t("menu.spam")}
            </DropdownMenuItem>
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      <TooltipContent>{t("toolbar.more")}</TooltipContent>
    </Tooltip>
  );
}
