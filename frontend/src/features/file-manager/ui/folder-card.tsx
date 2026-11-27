"use client";

import { useDroppable } from "@dnd-kit/react";
import { cn } from "cn";
import { Folder, FolderOpen } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatBytes } from "@/i18n/format-units";
import { Link } from "@/lib/navigation";

import type { FileFolder } from "../domain/contract";
import type { FileManagerView } from "../domain/files";
import { folderHref } from "../domain/paths";
import { ItemActionsButton, ItemContextMenu } from "./file-actions";
import { useFileManager } from "./file-manager-store";
import { LeoFileIcon } from "./leo-file-icon";
import { useAgo } from "./use-ago";

type FolderCardProps = {
  folder: FileFolder;
  stats: { count: number; bytes: number; updated: string };
  view: FileManagerView;
};

/** A folder you can open on its own page, right-click, and drop files onto; marked when Leo reads it. */
export function FolderCard({ folder, stats, view }: FolderCardProps) {
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const ago = useAgo();
  const { base, selected } = useFileManager();
  const selectableId = `folder:${folder.id}`;
  const isSelected = selected.has(selectableId);
  const { ref, isDropTarget } = useDroppable({
    id: selectableId,
    type: "folder",
    accept: "file",
    data: { folderId: folder.id },
  });
  const Icon = isDropTarget ? FolderOpen : Folder;
  let note = t("folders.updated", { ago: ago(stats.updated) });
  if (isDropTarget) note = folder.leo ? t("folders.dropHereLeo") : t("folders.dropHere");

  return (
    <ItemContextMenu target={{ kind: "folder", folder }}>
      <Card
        ref={ref}
        size="sm"
        data-selectable-id={selectableId}
        className={cn(
          "relative transition-[box-shadow,background-color] has-[[data-open-folder]:focus-visible]:ring-2 has-[[data-open-folder]:focus-visible]:ring-ring",
          isSelected && "bg-primary/5 ring-2 ring-primary",
          isDropTarget && "bg-primary/5 ring-2 ring-primary",
        )}
      >
        <CardContent>
          <div
            className={cn(
              "relative flex h-36 flex-col rounded-lg bg-muted/50 text-muted-foreground transition-colors",
              isDropTarget && "bg-primary/10 text-primary ring-2 ring-primary",
            )}
          >
            {folder.leo ? (
              <Badge variant="secondary" title={t("folders.leoReadsAll")} className="absolute start-2 top-2 z-10">
                <LeoFileIcon />
                Leo
              </Badge>
            ) : null}
            <div className="flex flex-1 items-center justify-center">
              <Icon className="size-24" aria-hidden="true" />
            </div>
            <div className="flex items-center justify-between gap-3 px-3 pb-3 text-xs">
              <span>{t("folders.fileCount", { count: stats.count })}</span>
              <span className="tabular-nums">{formatBytes(locale, stats.bytes)}</span>
            </div>
          </div>
        </CardContent>
        <CardHeader>
          <CardTitle className="truncate" dir="auto">
            {/* Stretched over the card, so the whole folder icon area opens the folder. */}
            <Link
              href={folderHref(folder.id, view, base)}
              data-open-folder
              className="outline-none after:absolute after:inset-0 after:content-[''] hover:underline"
            >
              {folder.name}
            </Link>
          </CardTitle>
          <CardDescription className="truncate text-xs">{note}</CardDescription>
          <CardAction className="relative z-10">
            <ItemActionsButton target={{ kind: "folder", folder }} />
          </CardAction>
        </CardHeader>
      </Card>
    </ItemContextMenu>
  );
}
