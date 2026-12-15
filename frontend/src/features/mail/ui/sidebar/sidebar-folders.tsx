"use client";

import { useState } from "react";

import { Folder, Plus } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { NameDialog, type NameRequest } from "@/components/name-dialog";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { SidebarGroup, SidebarGroupAction, SidebarGroupLabel } from "@/components/ui/sidebar-sections";

import type { MailFolder } from "../../domain/types";
import { mailRoute, useMailPlace } from "../../model/mail-route";
import { useFolders } from "../../model/queries";
import { useOrganizing } from "../../model/use-organizing";

/** Папки человека на почтовом сервере; системные папки — в основном меню выше. */
export function SidebarFolders() {
  const t = useTranslations("mail.folders");
  const folders = useFolders();
  const organizing = useOrganizing();
  const [request, setRequest] = useState<NameRequest | null>(null);
  const own = (folders.data ?? []).filter((item) => item.role === "other");

  const create = () =>
    setRequest({ title: t("create"), initial: "", submitLabel: t("createAction"), onSubmit: organizing.createFolder });

  return (
    <SidebarGroup className="group-data-[state=collapsed]:hidden">
      <SidebarGroupLabel className="font-normal text-sm">{t("title")}</SidebarGroupLabel>
      <SidebarGroupAction onClick={create} aria-label={t("create")} title={t("create")}>
        <Plus />
      </SidebarGroupAction>
      <SidebarMenu className="gap-0.5">
        {own.map((folder) => (
          <FolderItem
            key={folder.id}
            folder={folder}
            onRename={() =>
              setRequest({
                title: t("rename"),
                initial: folder.name,
                submitLabel: t("renameAction"),
                onSubmit: (name) => organizing.renameFolder(folder.id, name),
              })
            }
            onDelete={() => void organizing.deleteFolder(folder.id)}
          />
        ))}
        {folders.isSuccess && own.length === 0 ? (
          <p className="px-2 text-muted-foreground text-xs">{t("empty")}</p>
        ) : null}
      </SidebarMenu>
      <NameDialog request={request} onClose={() => setRequest(null)} />
    </SidebarGroup>
  );
}

function FolderItem({
  folder,
  onRename,
  onDelete,
}: {
  folder: MailFolder;
  onRename: () => void;
  onDelete: () => void;
}) {
  const t = useTranslations("mail.folders");
  const format = useFormatter();
  const place = useMailPlace();
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <SidebarMenuItem>
          <SidebarMenuButton
            isActive={place.kind === "folder" && place.folderId === folder.id}
            onClick={() => mailRoute.go({ kind: "folder", folderId: folder.id })}
          >
            <Folder />
            <span dir="auto" className="truncate text-sm">
              {folder.name}
            </span>
          </SidebarMenuButton>
          {folder.unread > 0 ? (
            <SidebarMenuBadge className="tabular-nums">{format.number(folder.unread)}</SidebarMenuBadge>
          ) : null}
        </SidebarMenuItem>
      </ContextMenuTrigger>
      <ContextMenuContent>
        <ContextMenuItem onSelect={onRename}>{t("rename")}</ContextMenuItem>
        <ContextMenuItem variant="destructive" onSelect={onDelete}>
          {t("delete")}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
