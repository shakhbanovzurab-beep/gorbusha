"use client";

import { useTranslations } from "use-intl";

import type { FileManagerView } from "../domain/files";
import { useFileManager } from "./file-manager-store";
import { FilesSection } from "./files-section";
import { LeoLimitNotice } from "./leo-limit-notice";
import { StorageMeter } from "./storage-meter";

/** The file manager's home: the storage meter, then folders and every file in one list. */
export function AllFilesView({ view }: { view: FileManagerView }) {
  const t = useTranslations("fileManager");
  const { files } = useFileManager();

  return (
    <>
      <StorageMeter />
      <LeoLimitNotice />
      <FilesSection
        files={files}
        view={view}
        heading={t("myFiles")}
        showFolder
        showFolders
        folderId={null}
        empty={{
          title: t("allFiles.emptyTitle"),
          description: t("allFiles.emptyDescription"),
        }}
      />
    </>
  );
}
