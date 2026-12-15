import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { browserUploadPorts, uploadFile } from "@/lib/uploads/upload-file";

import { draftsApi } from "../api/drafts-api";
import type { MailDraftFile } from "../domain/types";
import { composer } from "./composer-store";

/** Файлы письма вместе — до 20 МиБ: так оно проходит SMTP и в base64 (ADR 0100). */
export const FILES_LIMIT = 20 * 1024 * 1024;

/**
 * Загружает файлы в бакет (назначение `mail_attachment`), показывая прогресс каждого, и прикрепляет их к черновику.
 * Файл, не влезающий в лимит, не начинает загрузку; ошибка видна у самого файла и в уведомлении.
 */
export function useAttachments() {
  const t = useTranslations("mailCompose.compose");

  const attach = async (files: File[], inline = false): Promise<MailDraftFile[]> => {
    const { draftId } = composer.state();
    if (!draftId || files.length === 0) return [];
    const used = composer.state().files.reduce((sum, item) => sum + item.size_bytes, 0);
    let budget = FILES_LIMIT - used;
    const added: MailDraftFile[] = [];
    await Promise.all(
      files.map(async (file) => {
        if (file.size > budget) {
          toast.error(t("tooLarge", { name: file.name }));
          return;
        }
        budget -= file.size;
        const key = crypto.randomUUID();
        composer.upload({ key, name: file.name, size: file.size, sent: 0, failed: false });
        try {
          const uploadId = await uploadFile(file, browserUploadPorts("mail_attachment"), (sent) =>
            composer.progress(key, { sent }),
          );
          const attached = await draftsApi.attach(draftId, uploadId, inline);
          composer.uploaded(key);
          composer.addFile(attached);
          added.push(attached);
        } catch {
          composer.progress(key, { failed: true });
          toast.error(t("uploadFailed", { name: file.name }));
        }
      }),
    );
    return added;
  };

  const detach = async (fileId: string) => {
    const { draftId } = composer.state();
    if (!draftId) return;
    composer.dropFile(fileId);
    try {
      await draftsApi.detach(draftId, fileId);
    } catch {
      toast.error(t("detachFailed"));
      const fresh = await draftsApi.get(draftId).catch(() => null);
      if (fresh) composer.saved(fresh);
    }
  };

  return { attach, detach };
}
