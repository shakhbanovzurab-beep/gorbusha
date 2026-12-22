"use client";

import { CheckSquare, FolderInput, Trash2, X } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";

import { folderStats } from "../domain/files";
import { deleteFile, moveFile } from "../model/file-actions";
import { deleteFolder } from "../model/folder-actions";
import { useFileActionWords } from "../model/words";
import { useFileManager } from "./file-manager-store";

/** Bulk actions for the files and folders selected by the marquee. */
export function SelectionBar() {
  const t = useTranslations("fileManager");
  const common = useTranslations("common");
  const words = useFileActionWords();
  const { files, folders, selected, setSelected } = useFileManager();
  const selectedFiles = files.filter((file) => selected.has(`file:${file.id}`));
  const selectedFolders = folders.filter((folder) => selected.has(`folder:${folder.id}`));

  if (selected.size === 0) return null;

  const move = (folderId: string | null, name: string) => {
    void Promise.all(selectedFiles.map((file) => moveFile(file, folderId, name, words))).then(() =>
      setSelected(new Set()),
    );
  };

  const remove = () => {
    for (const file of selectedFiles) deleteFile(file, words);
    for (const folder of selectedFolders) deleteFolder(folder, folderStats(folder, files).count, words);
    setSelected(new Set());
  };

  return (
    <div
      data-selection-bar
      data-floating-bar
      className="fixed bottom-(--panel-dock) left-1/2 z-50 flex w-[min(42rem,calc(100vw-2rem))] -translate-x-1/2 flex-wrap items-center gap-2 rounded-xl border bg-popover px-3 py-2 shadow-lg"
    >
      <span className="flex items-center gap-2 font-medium text-sm">
        <CheckSquare className="size-4 text-muted-foreground" aria-hidden="true" />
        {t("selection.selected", { count: String(selected.size) })}
      </span>

      <div className="ms-auto flex flex-wrap items-center gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" disabled={selectedFiles.length === 0}>
              <FolderInput data-icon="inline-start" />
              {t("menu.moveTo")}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuItem
              disabled={selectedFiles.every((file) => file.folder_id === null)}
              onSelect={() => move(null, t("myFiles"))}
            >
              <FolderInput />
              {t("myFiles")}
            </DropdownMenuItem>
            {folders.length > 0 ? <DropdownMenuSeparator /> : null}
            {folders.map((folder) => (
              <DropdownMenuItem key={folder.id} onSelect={() => move(folder.id, folder.name)}>
                <span className="truncate" dir="auto">
                  {folder.name}
                </span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        <Button variant="outline" size="sm" onClick={remove}>
          <Trash2 data-icon="inline-start" />
          {common("actions.delete")}
        </Button>

        <Button variant="ghost" size="icon-sm" aria-label={t("selection.clear")} onClick={() => setSelected(new Set())}>
          <X />
        </Button>
      </div>
    </div>
  );
}
