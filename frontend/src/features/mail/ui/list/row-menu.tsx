"use client";

import type { ReactNode } from "react";

import { Archive, Copy, FolderInput, Mail, MailOpen, ShieldAlert, Star, Tag, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent, ContextMenuGroup } from "@/components/ui/context-menu";
import { ContextMenuCheckboxItem, ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";
import { ContextMenuSub, ContextMenuSubContent, ContextMenuSubTrigger } from "@/components/ui/context-menu-sub";
import { copyText } from "@/lib/copy-text";

import type { MailMessage } from "../../domain/types";
import { useLabels } from "../../model/queries";
import { useMailActions } from "../../model/use-mail-actions";

/** Контекстное меню письма: прочитать, отметить, метки, папка, архив, спам, удалить, скопировать адрес. */
export function RowMenu({ message, children }: { message: MailMessage; children: ReactNode }) {
  const t = useTranslations("mail.actions");
  const actions = useMailActions();
  const labels = useLabels();
  const ids = [message.id];
  const own = new Set(message.labels);
  const folders = (actions.folders.data ?? []).filter(
    (item) => item.id !== message.folder_id && item.role !== "drafts",
  );

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-60">
        <ContextMenuGroup>
          <ContextMenuItem onSelect={() => void actions.read(ids, !message.seen)}>
            {message.seen ? <Mail /> : <MailOpen />}
            {message.seen ? t("markUnread") : t("markRead")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={() => void actions.star(ids, !message.starred)}>
            <Star />
            {message.starred ? t("unstar") : t("star")}
          </ContextMenuItem>
          <ContextMenuSub>
            <ContextMenuSubTrigger>
              <Tag />
              {t("label")}
            </ContextMenuSubTrigger>
            <ContextMenuSubContent>
              {(labels.data ?? []).map((label) => (
                <ContextMenuCheckboxItem
                  key={label.id}
                  checked={own.has(label.id)}
                  onCheckedChange={(on) => void actions.label(label.id, ids, on)}
                >
                  <span dir="auto">{label.name}</span>
                </ContextMenuCheckboxItem>
              ))}
              {labels.data?.length === 0 ? <ContextMenuItem disabled>{t("noLabels")}</ContextMenuItem> : null}
            </ContextMenuSubContent>
          </ContextMenuSub>
          <ContextMenuSub>
            <ContextMenuSubTrigger>
              <FolderInput />
              {t("moveTo")}
            </ContextMenuSubTrigger>
            <ContextMenuSubContent>
              {folders.map((folder) => (
                <ContextMenuItem key={folder.id} onSelect={() => void actions.move(ids, folder)}>
                  <span dir="auto">{folder.name}</span>
                </ContextMenuItem>
              ))}
            </ContextMenuSubContent>
          </ContextMenuSub>
        </ContextMenuGroup>
        <ContextMenuSeparator />
        <ContextMenuGroup>
          <ContextMenuItem onSelect={() => void actions.archive(ids)}>
            <Archive />
            {t("archive")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={() => void actions.spam(ids)}>
            <ShieldAlert />
            {t("spam")}
          </ContextMenuItem>
          <ContextMenuItem
            onSelect={() =>
              copyText(message.from_address).then(
                () => toast.success(t("copied")),
                () => toast.error(t("copyFailed")),
              )
            }
          >
            <Copy />
            {t("copySender")}
          </ContextMenuItem>
          <ContextMenuItem variant="destructive" onSelect={() => void actions.remove(ids)}>
            <Trash2 />
            {t("delete")}
          </ContextMenuItem>
        </ContextMenuGroup>
      </ContextMenuContent>
    </ContextMenu>
  );
}
