"use client";

import { useState } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { filesApi } from "@/features/file-manager/api/files-api";
import { browserUploadPorts, uploadFile } from "@/lib/uploads/upload-file";

import type { ComposeAttachment } from "../domain/compose";

/** Загружает выбранные файлы и регистрирует их в «Файлах», возвращая то, что принимает письмо. */
async function uploadFiles(files: File[]): Promise<ComposeAttachment[]> {
  const ports = browserUploadPorts("message_attachment");
  const uploadIds = await Promise.all(files.map((file) => uploadFile(file, ports, () => undefined)));
  const { files: added } = await filesApi.register(uploadIds, { folderId: null, leo: false });
  return added.map((file) => ({ id: file.id, name: file.name }));
}

/** Загружает файлы в «Файлы» аккаунта и отвечает идентификаторами, которые принимает отправка письма. */
export function useAttachmentUpload() {
  const t = useTranslations("mail");
  const [uploading, setUploading] = useState(false);

  const upload = (files: File[]): Promise<ComposeAttachment[]> => {
    if (files.length === 0) return Promise.resolve([]);
    setUploading(true);
    return uploadFiles(files)
      .catch(() => {
        toast.error(t("toasts.actionFailed"));
        return [];
      })
      .finally(() => setUploading(false));
  };

  return { upload, uploading };
}
