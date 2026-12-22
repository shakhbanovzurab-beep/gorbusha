"use client";

import { useState } from "react";

import { cn } from "cn";
import { Plus } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { SidebarGroup, SidebarGroupAction, SidebarGroupLabel } from "@/components/ui/sidebar-sections";

import { folderTree, folderWithInside, LABEL_TEXT } from "../../domain/places";
import type { FolderIcon, LabelColor, MailFolder } from "../../domain/types";
import { mailRoute, useMailPlace } from "../../model/mail-route";
import { useFolders } from "../../model/queries";
import { useOrganizing } from "../../model/use-organizing";
import { FolderDialog, type FolderRequest } from "./folder-dialog";
import { FOLDER_ICONS } from "./folder-icons";

const NEW_FOLDER = { name: "", icon: "folder", color: "gray", parentId: null } as const;

/** Папки человека на почтовом сервере деревом; системные папки — в основном меню выше. */
export function SidebarFolders() {
  const t = useTranslations("mail.folders");
  const folders = useFolders();
  const organizing = useOrganizing();
  const [request, setRequest] = useState<FolderRequest | null>(null);
  const own = (folders.data ?? []).filter((item) => item.role === "other");
  const tree = folderTree(own);

  const create = (parentId: string | null) =>
    setRequest({ mode: "create", looks: { ...NEW_FOLDER, parentId }, onSubmit: organizing.createFolder });

  return (
    <SidebarGroup className="group-data-[state=collapsed]:hidden">
      <SidebarGroupLabel className="font-normal text-sm">{t("title")}</SidebarGroupLabel>
      <SidebarGroupAction onClick={() => create(null)} aria-label={t("create")} title={t("create")}>
        <Plus />
      </SidebarGroupAction>
      <SidebarMenu className="gap-0.5">
        {tree.map(({ folder, depth }) => (
          <FolderItem
            key={folder.id}
            folder={folder}
            depth={depth}
            onCreateInside={() => create(folder.id)}
            onEdit={() =>
              setRequest({
                mode: "edit",
                exclude: folderWithInside(own, folder.id),
                looks: {
                  name: folder.leaf,
                  icon: folder.icon as FolderIcon,
                  color: folder.color as LabelColor,
                  parentId: folder.parent_id,
                },
                onSubmit: (looks) => organizing.editFolder(folder.id, looks, folder.parent_id),
              })
            }
            onDelete={() => void organizing.deleteFolder(folder.id)}
          />
        ))}
        {folders.isSuccess && tree.length === 0 ? (
          <p className="px-2 text-muted-foreground text-xs">{t("empty")}</p>
        ) : null}
      </SidebarMenu>
      <FolderDialog request={request} parents={tree} onClose={() => setRequest(null)} />
    </SidebarGroup>
  );
}

function FolderItem({
  folder,
  depth,
  onCreateInside,
  onEdit,
  onDelete,
}: {
  folder: MailFolder;
  depth: number;
  onCreateInside: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const t = useTranslations("mail.folders");
  const panels = useTranslations("mailPanels.folderDialog");
  const format = useFormatter();
  const place = useMailPlace();
  const Icon = FOLDER_ICONS[folder.icon as FolderIcon] ?? FOLDER_ICONS.folder;
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <SidebarMenuItem style={{ paddingInlineStart: `${depth * 14}px` }}>
          <SidebarMenuButton
            className={folder.unread > 0 ? "pe-13" : undefined}
            isActive={place.kind === "folder" && place.folderId === folder.id}
            onClick={() => mailRoute.go({ kind: "folder", folderId: folder.id })}
            title={folder.name}
          >
            <Icon className={cn(LABEL_TEXT[folder.color as LabelColor])} />
            <span dir="auto" className="truncate text-sm">
              {folder.leaf}
            </span>
          </SidebarMenuButton>
          {folder.unread > 0 ? (
            <SidebarMenuBadge className="tabular-nums">{format.number(folder.unread)}</SidebarMenuBadge>
          ) : null}
        </SidebarMenuItem>
      </ContextMenuTrigger>
      <ContextMenuContent>
        <ContextMenuItem onSelect={onCreateInside}>{panels("createInside")}</ContextMenuItem>
        <ContextMenuItem onSelect={onEdit}>{panels("edit")}</ContextMenuItem>
        <ContextMenuItem variant="destructive" onSelect={onDelete}>
          {t("delete")}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
