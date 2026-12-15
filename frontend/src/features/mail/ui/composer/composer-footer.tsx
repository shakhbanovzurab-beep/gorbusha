"use client";

import { useRef } from "react";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Paperclip, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";

import { composer, useComposer } from "../../model/composer-store";
import { deleteDraft, sendDraft } from "../../model/mail-commands";
import { mailKeys } from "../../model/queries";
import { useAttachments } from "../../model/use-attachments";
import { saveDraft } from "../../model/use-draft-sync";

type SendError =
  | "recipients_required"
  | "recipients_refused"
  | "message_empty"
  | "smtp_unavailable"
  | "smtp_refused"
  | "mailbox_auth_failed"
  | "attachments_too_large"
  | "draft_conflict";

const REASONS = new Set<string>([
  "recipients_required",
  "recipients_refused",
  "message_empty",
  "smtp_unavailable",
  "smtp_refused",
  "mailbox_auth_failed",
  "attachments_too_large",
  "draft_conflict",
]);

/** Отправить, прикрепить файлы, удалить черновик; ниже — состояние автосохранения. */
export function ComposerFooter() {
  const t = useTranslations("mailCompose.compose");
  const client = useQueryClient();
  const picker = useRef<HTMLInputElement>(null);
  const { attach } = useAttachments();
  const uploading = useComposer((state) => state.uploads.some((item) => !item.failed));
  const saving = useComposer((state) => state.saving);
  const dirty = useComposer((state) => state.dirty);
  const hasRecipients = useComposer((state) => state.body.to.length + state.body.cc.length + state.body.bcc.length > 0);

  const status = (isUploading: boolean, isSaving: boolean, isDirty: boolean) => {
    if (isUploading) return t("uploadingFiles");
    if (isSaving) return t("saving");
    return isDirty ? "" : t("saved");
  };

  const send = useMutation({
    mutationFn: async () => {
      const draftId = await saveDraft();
      if (!draftId) throw new Error("no draft");
      return sendDraft(draftId);
    },
    onSuccess: () => {
      composer.reset();
      toast.success(t("sent"));
      void client.invalidateQueries({ queryKey: mailKeys.all() });
    },
    onError: (error) => {
      const code = (error as { code?: string }).code ?? "";
      const reason = REASONS.has(code) ? (code as SendError) : "unknown";
      toast.error(t(`errors.${reason}`));
    },
  });

  const discard = async () => {
    const { draftId } = composer.state();
    composer.reset();
    if (!draftId) return;
    await deleteDraft(draftId).catch(() => toast.error(t("discardFailed")));
    void client.invalidateQueries({ queryKey: mailKeys.drafts() });
  };

  return (
    <footer className="flex items-center gap-2 border-t px-3 py-2">
      <Button onClick={() => send.mutate()} disabled={send.isPending || uploading || !hasRecipients}>
        {send.isPending ? (
          <Spinner data-icon="inline-start" />
        ) : (
          <Send data-icon="inline-start" className="rtl:-scale-x-100" />
        )}
        {t("send")}
      </Button>
      <Button
        variant="ghost"
        size="icon"
        onClick={() => picker.current?.click()}
        aria-label={t("attach")}
        title={t("attach")}
      >
        <Paperclip />
      </Button>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        onChange={(event) => {
          const files = [...(event.currentTarget.files ?? [])];
          event.currentTarget.value = "";
          void attach(files);
        }}
      />
      <span className="flex-1 text-muted-foreground text-xs" aria-live="polite">
        {status(uploading, saving, dirty)}
      </span>
      <Button variant="ghost" size="icon" onClick={() => void discard()} aria-label={t("discard")} title={t("discard")}>
        <Trash2 />
      </Button>
    </footer>
  );
}
