"use client";

import { Archive, ArrowLeft, FolderInput, Inbox, Mail, ShieldAlert, Star, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";
import { Separator } from "@/components/ui/separator";

import type { MailDetail } from "../../domain/types";
import { mailRoute } from "../../model/mail-route";
import { useMailActions } from "../../model/use-mail-actions";
import { LabelsMenu } from "./labels-menu";

/** Действия над открытой цепочкой — как в Timeweb: назад, архив, спам, удалить, непрочитанное, важное, метки, папка. */
export function ReaderToolbar({ message }: { message: MailDetail }) {
  const t = useTranslations("mail.actions");
  const actions = useMailActions();
  const ids = [message.id];
  const folders = (actions.folders.data ?? []).filter(
    (item) => item.id !== message.folder_id && item.role !== "drafts",
  );
  const inSpamOrTrash = message.folder_role === "spam" || message.folder_role === "trash";

  return (
    <div className="flex flex-wrap items-center gap-1 border-b px-2 py-1.5">
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => mailRoute.open(null)}
        aria-label={t("back")}
        title={t("back")}
      >
        <ArrowLeft className="rtl:-scale-x-100" />
      </Button>
      <Separator orientation="vertical" className="mx-1 h-5 data-vertical:self-center" />
      {inSpamOrTrash ? (
        <Button variant="ghost" size="sm" onClick={() => void actions.inbox(ids)}>
          <Inbox data-icon="inline-start" />
          {t("toInbox")}
        </Button>
      ) : (
        <Button variant="ghost" size="sm" onClick={() => void actions.archive(ids)}>
          <Archive data-icon="inline-start" />
          <span className="hidden xl:inline">{t("archive")}</span>
        </Button>
      )}
      {message.folder_role === "spam" ? null : (
        <Button variant="ghost" size="sm" onClick={() => void actions.spam(ids)}>
          <ShieldAlert data-icon="inline-start" />
          <span className="hidden xl:inline">{t("spam")}</span>
        </Button>
      )}
      <Button variant="ghost" size="sm" onClick={() => void actions.remove(ids)}>
        <Trash2 data-icon="inline-start" />
        <span className="hidden xl:inline">{t("delete")}</span>
      </Button>
      <Separator orientation="vertical" className="mx-1 h-5 data-vertical:self-center" />
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label={t("markUnread")}
        title={t("markUnread")}
        onClick={() => {
          void actions.read(ids, false);
          mailRoute.open(null);
        }}
      >
        <Mail />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-pressed={message.starred}
        aria-label={message.starred ? t("unstar") : t("star")}
        title={message.starred ? t("unstar") : t("star")}
        onClick={() => void actions.star(ids, !message.starred)}
      >
        <Star className={message.starred ? "fill-amber-400 text-amber-500" : undefined} />
      </Button>
      <LabelsMenu message={message} />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t("moveTo")} title={t("moveTo")}>
            <FolderInput />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuGroup>
            {folders.map((folder) => (
              <DropdownMenuItem key={folder.id} onSelect={() => void actions.move(ids, folder)}>
                <span dir="auto">{folder.name}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
