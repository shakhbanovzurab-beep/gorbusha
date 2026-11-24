"use client";

import { useRef } from "react";

import { Paperclip, X } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { useSendMail } from "../model/account-mail";
import { useAttachmentUpload } from "../model/attachments";
import { useCompose } from "../model/compose-store";

const addresses = (value: string) =>
  value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

/** New mail from the account's SMTP; the dialog keeps the draft open when sending fails. */
export function ComposeMail() {
  const t = useTranslations("mail");
  const compose = useCompose();
  const sendMail = useSendMail();
  const { upload, uploading } = useAttachmentUpload();
  const fileInput = useRef<HTMLInputElement>(null);
  const draft = compose.draft;

  const submit = async () => {
    const to = addresses(draft.to);
    if (to.length === 0 || draft.subject.trim() === "" || draft.text.trim() === "") {
      toast.error(t("compose.failed"));
      return;
    }
    try {
      await sendMail.mutateAsync({
        to,
        cc: addresses(draft.cc),
        subject: draft.subject.trim(),
        text: draft.text,
        attachment_file_ids: draft.attachments.map((item) => item.id),
      });
      toast.success(t("compose.sent"));
      compose.closeCompose();
    } catch {
      toast.error(t("toasts.sendFailed"));
    }
  };

  const pick = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const added = await upload(Array.from(files));
    compose.addAttachments(added);
  };

  return (
    <Dialog open={compose.open} onOpenChange={(open) => (open ? undefined : compose.closeCompose())}>
      <DialogContent className="flex max-h-[90dvh] flex-col gap-3 sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("compose.title")}</DialogTitle>
        </DialogHeader>
        <Input
          autoFocus
          value={draft.to}
          onChange={(event) => compose.setDraft({ ...draft, to: event.target.value })}
          placeholder={t("compose.to")}
          aria-label={t("compose.to")}
        />
        <Input
          value={draft.cc}
          onChange={(event) => compose.setDraft({ ...draft, cc: event.target.value })}
          placeholder={t("compose.cc")}
          aria-label={t("compose.cc")}
        />
        <Input
          value={draft.subject}
          onChange={(event) => compose.setDraft({ ...draft, subject: event.target.value })}
          placeholder={t("compose.subject")}
          aria-label={t("compose.subject")}
        />
        <Textarea
          value={draft.text}
          onChange={(event) => compose.setDraft({ ...draft, text: event.target.value })}
          placeholder={t("compose.body")}
          aria-label={t("compose.body")}
          dir="auto"
          className="min-h-64 resize-y"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            type="button"
            disabled={uploading}
            onClick={() => fileInput.current?.click()}
          >
            <Paperclip data-icon="inline-start" />
            {t("replyBar.attachFile")}
            {draft.attachments.length > 0 ? ` (${draft.attachments.length})` : ""}
          </Button>
          <input
            ref={fileInput}
            type="file"
            multiple
            hidden
            onChange={(event) => {
              void pick(event.target.files);
              event.target.value = "";
            }}
          />
          {draft.attachments.map((item) => (
            <span key={item.id} className="flex items-center gap-1 rounded-md border px-2 py-1 text-xs">
              <span dir="auto" className="max-w-48 truncate">
                {item.name}
              </span>
              <button
                type="button"
                aria-label={t("compose.removeAttachment", { name: item.name })}
                onClick={() => compose.removeAttachment(item.id)}
              >
                <X className="size-3" />
              </button>
            </span>
          ))}
        </div>
        <div className="flex justify-end">
          <Button disabled={sendMail.isPending || uploading} onClick={() => void submit()}>
            {t("compose.send")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
