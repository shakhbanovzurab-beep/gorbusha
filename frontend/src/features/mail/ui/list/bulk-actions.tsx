"use client";

import { Archive, FolderInput, Mail, MailOpen, ShieldAlert, Star, Tag, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import type { MailMessage } from "../../domain/types";
import { useLabels } from "../../model/queries";
import { useMailActions } from "../../model/use-mail-actions";

/** Массовые действия над выбранными письмами. */
export function BulkActions({ ids, items }: { ids: string[]; items: MailMessage[] }) {
  const t = useTranslations("mail.actions");
  const actions = useMailActions();
  const labels = useLabels();
  const wanted = new Set(ids);
  const chosen = items.filter((item) => wanted.has(item.id));
  const allRead = chosen.every((item) => item.seen);
  const allStarred = chosen.length > 0 && chosen.every((item) => item.starred);
  const folders = (actions.folders.data ?? []).filter((item) => item.role !== "drafts");

  const icon = (label: string, Icon: typeof Mail, onClick: () => void) => (
    <Button variant="ghost" size="icon-sm" aria-label={label} title={label} onClick={onClick}>
      <Icon />
    </Button>
  );

  return (
    <div className="flex items-center gap-0.5">
      {allRead
        ? icon(t("markUnread"), Mail, () => void actions.read(ids, false))
        : icon(t("markRead"), MailOpen, () => void actions.read(ids, true))}
      {icon(allStarred ? t("unstar") : t("star"), Star, () => void actions.star(ids, !allStarred))}
      {icon(t("archive"), Archive, () => void actions.archive(ids))}
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t("moveTo")} title={t("moveTo")}>
            <FolderInput />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuGroup>
            {folders.map((folder) => (
              <DropdownMenuItem key={folder.id} onSelect={() => void actions.move(ids, folder)}>
                <span dir="auto">{folder.name}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t("label")} title={t("label")}>
            <Tag />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuGroup>
            {(labels.data ?? []).map((label) => (
              <DropdownMenuItem key={label.id} onSelect={() => void actions.label(label.id, ids, true)}>
                <span dir="auto">{label.name}</span>
              </DropdownMenuItem>
            ))}
            {labels.data?.length === 0 ? <DropdownMenuItem disabled>{t("noLabels")}</DropdownMenuItem> : null}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      {icon(t("spam"), ShieldAlert, () => void actions.spam(ids))}
      {icon(t("delete"), Trash2, () => void actions.remove(ids))}
    </div>
  );
}
