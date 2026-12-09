"use client";

import { createContext, type ReactNode, use, useEffect, useMemo, useState } from "react";

import { useTranslations } from "use-intl";

import { NameDialog, type NameRequest } from "@/components/name-dialog";
import { usePathname, useRouter } from "@/lib/navigation";

import type { FileFolder, FileItem, FilesResponse } from "../domain/contract";
import type { FileManagerView } from "../domain/files";
import { DEFAULT_FILTER, type FileFilter } from "../domain/filters";
import { fileManagerRoot, folderHref, rootHref } from "../domain/paths";
import { renameFile } from "../model/file-actions";
import { createFolder, renameFolder } from "../model/folder-actions";
import { type FileActionWords, useFileActionWords } from "../model/words";
import { ShareDialog } from "./share-dialog";

/** The grid/list choice in the current URL, so navigating between folders keeps it. Event handlers only. */
const currentView = (): FileManagerView =>
  new URLSearchParams(window.location.search).get("view") === "list" ? "list" : "grid";

type FileManagerActions = {
  /** Navigates to the folder's own page, or back to all files for `null`. */
  openFolder: (folderId: string | null) => void;
  renameFile: (file: FileItem) => void;
  renameFolder: (folder: FileFolder) => void;
  shareFile: (file: FileItem) => void;
  newFolder: () => void;
};

type FileManagerContextValue = FilesResponse & {
  filter: FileFilter;
  /** The panel's files root: /app/file-manager or /store/file-manager. */
  base: string;
  setFilter: (filter: FileFilter) => void;
  /** Selected items as `file:<id>` or `folder:<id>`, for the marquee and bulk actions. */
  selected: ReadonlySet<string>;
  setSelected: (selected: ReadonlySet<string>) => void;
  actions: FileManagerActions;
};

const FileManagerContext = createContext<FileManagerContextValue | null>(null);
const NO_SELECTION: ReadonlySet<string> = new Set();

export function useFileManager() {
  const value = use(FileManagerContext);
  if (!value) throw new Error("useFileManager must be used inside <FileManagerProvider>");
  return value;
}

type Dialogs = {
  push: (href: string) => void;
  askName: (request: NameRequest) => void;
  shareFile: (file: FileItem) => void;
};

/** The dialogs every page opens. */
function makeActions(
  { push, askName, shareFile }: Dialogs,
  t: ReturnType<typeof useTranslations<"fileManager">>,
  words: FileActionWords,
  base: string,
): FileManagerActions {
  const { common } = words;
  return {
    openFolder: (folderId) =>
      push(folderId ? folderHref(folderId, currentView(), base) : rootHref(currentView(), base)),
    renameFile: (file) =>
      askName({
        title: t("dialogs.renameFile"),
        initial: file.name,
        submitLabel: common("actions.rename"),
        onSubmit: (name) => void renameFile(file.id, name, words),
      }),
    renameFolder: (folder) =>
      askName({
        title: t("dialogs.renameFolder"),
        initial: folder.name,
        submitLabel: common("actions.rename"),
        onSubmit: (name) => void renameFolder(folder, name, words),
      }),
    shareFile,
    newFolder: () =>
      askName({
        title: t("folders.new"),
        initial: t("folders.untitled"),
        submitLabel: common("actions.create"),
        onSubmit: (name) => void createFolder(name, words),
      }),
  };
}

/** The loaded files with the dialogs every page shares. */
export function FileManagerProvider({ data, children }: { data: FilesResponse; children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const base = fileManagerRoot(pathname);
  const t = useTranslations("fileManager");
  const words = useFileActionWords();
  const [filter, setFilter] = useState(DEFAULT_FILTER);
  const [selection, setSelection] = useState<{ path: string; ids: ReadonlySet<string> }>({
    path: pathname,
    ids: NO_SELECTION,
  });
  const [nameRequest, setNameRequest] = useState<NameRequest | null>(null);
  const [shareTarget, setShareTarget] = useState<FileItem | null>(null);
  const selected = selection.path === pathname ? selection.ids : NO_SELECTION;

  useEffect(() => {
    const clear = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Element && target.closest("[data-selectable-id], [data-selection-bar], [role='menu']"))
        return;
      setSelection((current) => (current.ids.size === 0 ? current : { path: pathname, ids: NO_SELECTION }));
    };
    document.addEventListener("pointerdown", clear);
    return () => document.removeEventListener("pointerdown", clear);
  }, [pathname]);

  const value = useMemo(() => {
    const dialogs = {
      push: router.push,
      askName: setNameRequest,
      shareFile: setShareTarget,
    };
    const actions = makeActions(dialogs, t, words, base);
    const setSelected = (ids: ReadonlySet<string>) => setSelection({ path: pathname, ids });
    return { ...data, filter, base, setFilter, selected, setSelected, actions };
  }, [data, filter, base, pathname, selected, router.push, t, words]);

  return (
    <FileManagerContext value={value}>
      {children}
      <NameDialog request={nameRequest} onClose={() => setNameRequest(null)} />
      <ShareDialog file={shareTarget} onOpenChange={(open) => (open ? undefined : setShareTarget(null))} />
    </FileManagerContext>
  );
}
