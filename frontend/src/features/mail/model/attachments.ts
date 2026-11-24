"use client";

import { useState } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { filesApi } from "@/features/file-manager/api/files-api";
import { browserUploadPorts, uploadFile } from "@/lib/uploads/upload-file";

import type { ComposeAttachment } from "../domain/compose";

/** Uploads picked files into the account's Files and answers the ids the mail sender accepts. */
export function useAttachmentUpload() {
  const t = useTranslations("mail");
  const [uploading, setUploading] = useState(false);

  const upload = async (files: File[]): Promise<ComposeAttachment[]> => {
    if (files.length === 0) return [];
    setUploading(true);
    try {
      const ports = browserUploadPorts("message_attachment");
      const uploadIds: string[] = [];
      for (const file of files) {
        uploadIds.push(await uploadFile(file, ports, () => undefined));
      }
      const { files: added } = await filesApi.register(uploadIds, { folderId: null, leo: false });
      return added.map((file) => ({ id: file.id, name: file.name }));
    } catch {
      toast.error(t("toasts.actionFailed"));
      return [];
    } finally {
      setUploading(false);
    }
  };

  return { upload, uploading };
}
