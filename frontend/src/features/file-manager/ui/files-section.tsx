"use client";

import type { ReactNode } from "react";

import { FilterX, FolderOpen, FolderPlus, Grid2X2, List } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Link } from "@/lib/navigation";

import type { FileItem } from "../domain/contract";
import type { FileManagerView } from "../domain/files";
import { applyFilter, DEFAULT_FILTER } from "../domain/filters";
import { FileGridView } from "./file-grid-view";
import { FileListView } from "./file-list-view";
import { useFileManager } from "./file-manager-store";
import { FileManagerToolbar } from "./file-manager-toolbar";
import { SelectionBar } from "./selection-bar";
import { SelectionSurface } from "./selection-surface";
import { StorageMeter } from "./storage-meter";
import { FileDropZone, UploadButton } from "./upload";
import { UploadTray } from "./upload-tray";

type FilesSectionProps = {
  files: FileItem[];
  view: FileManagerView;
  /** Rendered as the section's labelled heading. */
  heading: ReactNode;
  /** Shown before the heading on the same row, such as a back button. */
  leading?: ReactNode;
  showFolder: boolean;
  /** Where uploads go: the folder being shown, or My files. */
  folderId: string | null;
  /** Show the account's folders first in the same grid or list, as the file manager's home does. */
  showFolders?: boolean;
  /** Rendered below the heading row and above the files, such as the storage meter on the home. */
  belowHeader?: ReactNode;
  empty: { title: string; description: string };
};

function NothingHere({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: typeof FolderOpen;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <Empty className="min-h-48 border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <Icon />
        </EmptyMedia>
        <EmptyTitle>{title}</EmptyTitle>
        <EmptyDescription>{description}</EmptyDescription>
      </EmptyHeader>
      {action ? <EmptyContent>{action}</EmptyContent> : null}
    </Empty>
  );
}

/** A heading row with filter, view toggle and upload, then the files as a grid or a table. Files dropped here upload. */
export function FilesSection({
  files,
  view,
  heading,
  leading,
  showFolder,
  folderId,
  showFolders,
  belowHeader,
  empty,
}: FilesSectionProps) {
  const t = useTranslations("fileManager");
  const format = useFormatter();
  const { filter, setFilter, folders, actions } = useFileManager();
  const shown = applyFilter(files, filter);
  const folderCount = showFolders ? folders.length : 0;
  const total = shown.length + folderCount;
  const nothing = files.length === 0 && folderCount === 0;
  const noMatch = files.length > 0 && shown.length === 0 && folderCount === 0;

  return (
    <FileDropZone folderId={folderId}>
      <div className="flex flex-col gap-3 sm:grid sm:grid-cols-[auto_1fr_auto] sm:items-center sm:gap-4">
        <div className="flex min-w-0 items-center gap-2">
          {leading}
          <h2 className="flex min-w-0 items-center gap-1 font-medium text-lg">{heading}</h2>
          <span className="text-muted-foreground text-sm tabular-nums">{format.number(total)}</span>
        </div>
        <div className="flex justify-center sm:justify-self-center">
          <StorageMeter />
        </div>
        <div className="flex flex-wrap items-center gap-2 sm:justify-self-end">
          <FileManagerToolbar />
          <ToggleGroup
            type="single"
            variant="outline"
            size="sm"
            spacing={0}
            value={view}
            aria-label={t("section.view")}
          >
            <ToggleGroupItem value="grid" asChild>
              <Link href="?view=grid" prefetch={false} replace scroll={false}>
                <Grid2X2 />
                {t("section.grid")}
              </Link>
            </ToggleGroupItem>
            <ToggleGroupItem value="list" asChild>
              <Link href="?view=list" prefetch={false} replace scroll={false}>
                <List />
                {t("section.list")}
              </Link>
            </ToggleGroupItem>
          </ToggleGroup>
          {showFolders ? (
            <Button variant="outline" size="sm" onClick={actions.newFolder}>
              <FolderPlus data-icon="inline-start" />
              {t("folders.new")}
            </Button>
          ) : null}
          <UploadButton folderId={folderId} />
        </div>
      </div>
      <UploadTray />
      {belowHeader}
      <SelectionBar />
      <SelectionSurface>
        {nothing ? <NothingHere icon={FolderOpen} {...empty} /> : null}
        {noMatch ? (
          <NothingHere
            icon={FilterX}
            title={t("section.noMatch")}
            description={t("section.noMatchDescription")}
            action={
              <Button variant="outline" size="sm" onClick={() => setFilter({ ...DEFAULT_FILTER, sort: filter.sort })}>
                {t("section.clearFilters")}
              </Button>
            }
          />
        ) : null}
        {total > 0 && view === "list" ? (
          <FileListView files={shown} showFolder={showFolder} showFolders={showFolders} view={view} />
        ) : null}
        {total > 0 && view === "grid" ? (
          <FileGridView files={shown} showFolder={showFolder} showFolders={showFolders} view={view} />
        ) : null}
      </SelectionSurface>
    </FileDropZone>
  );
}
