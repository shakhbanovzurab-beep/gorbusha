"use client";

import { createContext, type ReactNode, use, useMemo, useState } from "react";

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

/** The grid/list choice in the current URL, so navigating between folders keeps it. Event handlers only. */
const currentView = (): FileManagerView =>
  new URLSearchParams(window.location.search).get("view") === "list" ? "list" : "grid";

type FileManagerActions = {
  /** Navigates to the folder's own page, or back to all files for `null`. */
  openFolder: (folderId: string | null) => void;
  renameFile: (file: FileItem) => void;
  renameFolder: (folder: FileFolder) => void;
  newFolder: () => void;
};

type FileManagerContextValue = FilesResponse & {
  filter: FileFilter;
  /** The panel's files root: /app/file-manager or /store/file-manager. */
  base: string;
  setFilter: (filter: FileFilter) => void;
  actions: FileManagerActions;
};

const FileManagerContext = createContext<FileManagerContextValue | null>(null);

export function useFileManager() {
  const value = use(FileManagerContext);
  if (!value) throw new Error("useFileManager must be used inside <FileManagerProvider>");
  return value;
}

type Dialogs = {
  push: (href: string) => void;
  askName: (request: NameRequest) => void;
};

/** The dialogs every page opens. */
function makeActions(
  { push, askName }: Dialogs,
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
  const base = fileManagerRoot(usePathname());
  const t = useTranslations("fileManager");
  const words = useFileActionWords();
  const [filter, setFilter] = useState(DEFAULT_FILTER);
  const [nameRequest, setNameRequest] = useState<NameRequest | null>(null);

  const value = useMemo(() => {
    const dialogs = { push: router.push, askName: setNameRequest };
    const actions = makeActions(dialogs, t, words, base);
    return { ...data, filter, base, setFilter, actions };
  }, [data, filter, base, router.push, t, words]);

  return (
    <FileManagerContext value={value}>
      {children}
      <NameDialog request={nameRequest} onClose={() => setNameRequest(null)} />
    </FileManagerContext>
  );
}
