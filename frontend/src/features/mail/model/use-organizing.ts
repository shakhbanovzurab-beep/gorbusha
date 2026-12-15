import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { organizingApi } from "../api/organizing-api";
import type { FolderLooks, LabelColor } from "../domain/types";
import { mailRoute } from "./mail-route";
import { mailKeys } from "./queries";

/** Метки и папки: создать, переименовать, удалить; удалённое место закрывается. */
export function useOrganizing() {
  const client = useQueryClient();
  const t = useTranslations("mail.toasts");
  const refresh = () => {
    for (const queryKey of [mailKeys.labels(), mailKeys.folders(), mailKeys.lists()])
      void client.invalidateQueries({ queryKey });
  };
  const run = (call: () => Promise<unknown>, done?: string) =>
    call()
      .then(() => (done ? toast.success(done) : undefined))
      .catch((error: unknown) => {
        const code = (error as { code?: string }).code;
        if (code === "folder_has_subfolders") toast.error(t("folderHasSubfolders"));
        else if (code === "folder_move_into_itself") toast.error(t("folderMoveIntoItself"));
        else toast.error(code === "label_exists" || code === "folder_exists" ? t("nameTaken") : t("actionFailed"));
      })
      .finally(refresh);
  /** Удалённое место, если оно открыто, сменяется входящими. */
  const leave = (id: string) => {
    const place = mailRoute.current().place;
    const open = (place.kind === "label" && place.labelId === id) || (place.kind === "folder" && place.folderId === id);
    if (open) mailRoute.go({ kind: "view", view: "inbox" });
  };

  return {
    createLabel: (name: string, color: LabelColor) => run(() => organizingApi.createLabel(name, color)),
    editLabel: (id: string, name: string, color: LabelColor) => run(() => organizingApi.editLabel(id, { name, color })),
    deleteLabel: (id: string) => {
      leave(id);
      return run(() => organizingApi.deleteLabel(id), t("labelDeleted"));
    },
    createFolder: (looks: FolderLooks) => run(() => organizingApi.createFolder(looks)),
    /** Правка папки; родитель отправляется, только если человек его сменил, — тогда папка переносится. */
    editFolder: (id: string, looks: FolderLooks, parentBefore: string | null) =>
      run(() =>
        organizingApi.editFolder(id, {
          name: looks.name,
          icon: looks.icon,
          color: looks.color,
          ...(looks.parentId === parentBefore ? {} : { parent_id: looks.parentId }),
        }),
      ),
    deleteFolder: (id: string) => {
      leave(id);
      return run(() => organizingApi.deleteFolder(id), t("folderDeleted"));
    },
  };
}
