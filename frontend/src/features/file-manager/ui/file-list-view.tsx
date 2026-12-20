"use client";

import { useDraggable, useDroppable } from "@dnd-kit/react";
import { cn } from "cn";
import { Folder, FolderOpen, Star } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatBytes } from "@/i18n/format-units";
import { Link } from "@/lib/navigation";

import type { FileFolder, FileItem } from "../domain/contract";
import { type FileManagerView, folderStats } from "../domain/files";
import { folderHref } from "../domain/paths";
import { toggleStar } from "../model/file-actions";
import { useFileActionWords } from "../model/words";
import { ItemActionsButton, ItemContextMenu } from "./file-actions";
import { FileBadges } from "./file-badges";
import { fileIcons } from "./file-icons";
import { useFileManager } from "./file-manager-store";
import { LeoFileIcon } from "./leo-file-icon";
import { useAgo } from "./use-ago";

function FileRow({ file, folderName }: { file: FileItem; folderName: string | null }) {
  const { selected } = useFileManager();
  const selectableId = `file:${file.id}`;
  const isSelected = selected.has(selectableId);
  const { ref, handleRef, isDragging } = useDraggable({
    id: selectableId,
    type: "file",
    data: { fileId: file.id },
  });
  const FileIcon = fileIcons[file.kind];
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const ago = useAgo();
  const words = useFileActionWords();

  return (
    <ItemContextMenu target={{ kind: "file", file }}>
      <TableRow
        ref={ref}
        data-selectable-id={selectableId}
        className={cn("", isSelected && "bg-primary/5 ring-2 ring-primary ring-inset", isDragging && "opacity-40")}
      >
        <TableCell className="ps-0">
          <div className="flex min-w-0 items-center gap-3">
            <span ref={handleRef} data-drag-handle className="cursor-grab active:cursor-grabbing">
              <FileIcon className="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
            </span>
            <span className="min-w-0 max-w-[min(18rem,50vw)] truncate font-medium" dir="auto">
              {file.name}
            </span>
            <FileBadges file={file} folderName={folderName} className="hidden items-center gap-1.5 lg:flex" />
          </div>
        </TableCell>
        <TableCell className="hidden text-muted-foreground md:table-cell">{ago(file.modified_at)}</TableCell>
        <TableCell className="hidden text-muted-foreground tabular-nums sm:table-cell">
          {formatBytes(locale, file.size_bytes)}
        </TableCell>
        <TableCell>
          <div className="flex items-center justify-end">
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={t(file.starred ? "file.unstar" : "file.star", { name: file.name })}
              aria-pressed={file.starred}
              onClick={() => void toggleStar(file, words)}
            >
              <Star className={cn(file.starred && "fill-current")} />
            </Button>
            <ItemActionsButton target={{ kind: "file", file }} />
          </div>
        </TableCell>
      </TableRow>
    </ItemContextMenu>
  );
}

/** A folder as a row of the same list as the files; a dropped file moves into it. */
function FolderRow({ folder, view }: { folder: FileFolder; view: FileManagerView }) {
  const { ref, isDropTarget } = useDroppable({
    id: `folder:${folder.id}`,
    type: "folder",
    accept: "file",
    data: { folderId: folder.id },
  });
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const ago = useAgo();
  const { base, files, selected } = useFileManager();
  const stats = folderStats(folder, files);
  const selectableId = `folder:${folder.id}`;
  const isSelected = selected.has(selectableId);
  const Icon = isDropTarget ? FolderOpen : Folder;

  return (
    <ItemContextMenu target={{ kind: "folder", folder }}>
      <TableRow
        ref={ref}
        data-selectable-id={selectableId}
        className={cn(
          isSelected && "bg-primary/5 ring-2 ring-primary ring-inset",
          isDropTarget && "bg-primary/5 ring-2 ring-primary ring-inset",
        )}
      >
        <TableCell className="ps-0">
          <div className="flex min-w-0 items-center gap-3">
            <Link href={folderHref(folder.id, view, base)} className="flex min-w-0 items-center gap-3" dir="auto">
              <Icon
                className={cn("size-5 shrink-0", isDropTarget ? "text-primary" : "text-muted-foreground")}
                aria-hidden="true"
              />
              <span className="min-w-0 max-w-[min(18rem,50vw)] truncate font-medium hover:underline">
                {folder.name}
              </span>
            </Link>
            <span className="hidden text-muted-foreground text-xs sm:inline">
              {t("folders.fileCount", { count: stats.count })}
            </span>
            {folder.leo ? (
              <Badge variant="secondary" title={t("folders.leoReadsAll")}>
                <LeoFileIcon />
                Leo
              </Badge>
            ) : null}
          </div>
        </TableCell>
        <TableCell className="hidden text-muted-foreground md:table-cell">{ago(stats.updated)}</TableCell>
        <TableCell className="hidden text-muted-foreground tabular-nums sm:table-cell">
          {formatBytes(locale, stats.bytes)}
        </TableCell>
        <TableCell>
          <div className="flex items-center justify-end">
            <ItemActionsButton target={{ kind: "folder", folder }} />
          </div>
        </TableCell>
      </TableRow>
    </ItemContextMenu>
  );
}

/**
 * `showFolder` labels each file with its folder; pointless inside a folder, where they all share it.
 * `showFolders` puts the folders first in the same table, so the page has one list rather than two sections.
 */
export function FileListView({
  files,
  showFolder,
  showFolders,
  view,
}: {
  files: FileItem[];
  showFolder: boolean;
  showFolders?: boolean;
  view: FileManagerView;
}) {
  const t = useTranslations("fileManager");
  const common = useTranslations("common");
  const { folders } = useFileManager();
  const folderName = (file: FileItem) =>
    showFolder ? (folders.find((folder) => folder.id === file.folder_id)?.name ?? null) : null;

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="ps-0">{common("fields.name")}</TableHead>
          <TableHead className="hidden md:table-cell">{t("table.modified")}</TableHead>
          <TableHead className="hidden sm:table-cell">{t("table.size")}</TableHead>
          <TableHead className="w-20">
            <span className="sr-only">{t("table.actions")}</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {showFolders ? folders.map((folder) => <FolderRow key={folder.id} folder={folder} view={view} />) : null}
        {files.map((file) => (
          <FileRow key={file.id} file={file} folderName={folderName(file)} />
        ))}
      </TableBody>
    </Table>
  );
}
