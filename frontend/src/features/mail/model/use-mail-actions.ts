"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { mailApi } from "../api/account-mail-api";
import type { Flags } from "../domain/api-contract";
import type { Mail, MailFolder } from "../domain/mail";
import { mailFoldersKey, useMailFolders } from "./account-mail";
import { updateMail } from "./mail-store";

/** The mailbox actions that change the server: folder moves, read flags and attachment links. */
export function useMailCommands() {
  const client = useQueryClient();
  const t = useTranslations("mail");
  const common = useTranslations("common");
  const folders = useMailFolders();
  const folderId = (role: MailFolder) => folders.data?.find((item) => item.role === role)?.id;
  const settle = async () => {
    await client.invalidateQueries({ queryKey: ["mail"] });
    await client.invalidateQueries({ queryKey: mailFoldersKey() });
  };

  const move = async (mail: Mail, role: MailFolder): Promise<boolean> => {
    const target = folderId(role);
    if (!target) {
      toast.error(t("toasts.actionFailed"));
      return false;
    }
    const previous = mail.folder;
    updateMail(mail.id, () => ({ folder: role }));
    try {
      await mailApi.move(mail.id, target);
      toast(t("toasts.moved", { subject: mail.subject, folder: role }), {
        action: {
          label: common("actions.undo"),
          onClick: () => {
            const back = folderId(previous);
            if (!back) return;
            void mailApi.move(mail.id, back).then(settle, () => toast.error(t("toasts.actionFailed")));
          },
        },
      });
      await settle();
      return true;
    } catch {
      updateMail(mail.id, () => ({ folder: previous }));
      toast.error(t("toasts.actionFailed"));
      return false;
    }
  };

  const archiveMany = async (ids: readonly string[]) => {
    const target = folderId("archive");
    if (!target || ids.length === 0) return;
    ids.forEach((id) => updateMail(id, () => ({ folder: "archive" })));
    try {
      await Promise.all(ids.map((id) => mailApi.move(id, target)));
      toast(t("toasts.archived", { count: ids.length }));
      await settle();
    } catch {
      toast.error(t("toasts.actionFailed"));
      await settle();
    }
  };

  const setRead = async (mail: Mail, seen: boolean) => {
    updateMail(mail.id, () => ({ isRead: seen }));
    try {
      await mailApi.flags(mail.id, { seen } satisfies Flags);
      await settle();
    } catch {
      updateMail(mail.id, () => ({ isRead: !seen }));
      toast.error(t("toasts.actionFailed"));
    }
  };

  const download = async (attachmentId: string) => {
    try {
      const link = await mailApi.attachment(attachmentId);
      const anchor = document.createElement("a");
      anchor.href = link.url;
      anchor.download = link.filename;
      anchor.rel = "noreferrer";
      anchor.click();
    } catch {
      toast.error(t("toasts.actionFailed"));
    }
  };

  return {
    move,
    archive: (mail: Mail) => move(mail, "archive"),
    spam: (mail: Mail) => move(mail, "spam"),
    trash: (mail: Mail) => move(mail, "trash"),
    archiveMany,
    setRead,
    download,
    folders,
  };
}
