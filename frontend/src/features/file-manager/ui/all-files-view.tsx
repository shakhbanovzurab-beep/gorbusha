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
  const rootFiles = files.filter((file) => file.folder_id === null);

  return (
    <FilesSection
      files={rootFiles}
      view={view}
      heading={t("myFiles")}
      showFolder={false}
      showFolders
      folderId={null}
      belowHeader={
        <>
          <StorageMeter />
          <LeoLimitNotice />
        </>
      }
      empty={{
        title: t("allFiles.emptyTitle"),
        description: t("allFiles.emptyDescription"),
      }}
    />
  );
}
