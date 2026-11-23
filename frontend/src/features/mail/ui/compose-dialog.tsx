"use client";

import { useEffect, useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import type { MailDetail, SendMail } from "../domain/contract";
import { useAttachableFiles } from "../model/use-mail";

export type Draft = {
  to: string;
  cc: string;
  subject: string;
  text: string;
  attachments: string[];
};

export function emptyDraft(): Draft {
  return { to: "", cc: "", subject: "", text: "", attachments: [] };
}

export function replyDraft(message: MailDetail): Draft {
  const subject = message.subject.toLowerCase().startsWith("re:") ? message.subject : `Re: ${message.subject}`;
  const quoted = message.body_text
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");
  return {
    to: message.from_address,
    cc: "",
    subject,
    text: `\n\n${quoted}`,
    attachments: [],
  };
}

export function ComposeDialog({
  open,
  draft,
  sending,
  onOpenChange,
  onDraft,
  onSend,
}: {
  open: boolean;
  draft: Draft;
  sending: boolean;
  onOpenChange: (open: boolean) => void;
  onDraft: (draft: Draft) => void;
  onSend: (body: SendMail) => void;
}) {
  const t = useTranslations("mail");
  const files = useAttachableFiles();
  const [error, setError] = useState<string | null>(null);
  const [showFiles, setShowFiles] = useState(false);

  useEffect(() => {
    if (open) setError(null);
  }, [open]);

  const send = () => {
    const to = draft.to
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    if (to.length === 0 || draft.subject.trim() === "" || draft.text.trim() === "") {
      setError(t("compose.failed"));
      return;
    }
    onSend({
      to,
      cc: draft.cc
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
      subject: draft.subject.trim(),
      text: draft.text,
      attachment_file_ids: draft.attachments,
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col gap-3 sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("compose.title")}</DialogTitle>
        </DialogHeader>
        <Input
          value={draft.to}
          onChange={(event) => onDraft({ ...draft, to: event.target.value })}
          placeholder={t("compose.to")}
          aria-label={t("compose.to")}
        />
        <Input
          value={draft.cc}
          onChange={(event) => onDraft({ ...draft, cc: event.target.value })}
          placeholder={t("compose.cc")}
          aria-label={t("compose.cc")}
        />
        <Input
          value={draft.subject}
          onChange={(event) => onDraft({ ...draft, subject: event.target.value })}
          placeholder={t("compose.subject")}
          aria-label={t("compose.subject")}
        />
        <Textarea
          value={draft.text}
          onChange={(event) => onDraft({ ...draft, text: event.target.value })}
          placeholder={t("compose.body")}
          aria-label={t("compose.body")}
          className="min-h-64 resize-y"
        />
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Button variant="outline" size="sm" type="button" onClick={() => setShowFiles((open) => !open)}>
            {t("replyBar.attachFile")}
            {draft.attachments.length > 0 ? ` (${draft.attachments.length})` : ""}
          </Button>
          {showFiles ? (
            <div className="max-h-40 w-full overflow-auto rounded-lg border p-2">
              {(files.data?.files ?? []).slice(0, 50).map((file) => (
                <label key={file.id} className="flex items-center gap-2 py-0.5">
                  <input
                    type="checkbox"
                    checked={draft.attachments.includes(file.id)}
                    onChange={() =>
                      onDraft({
                        ...draft,
                        attachments: draft.attachments.includes(file.id)
                          ? draft.attachments.filter((id) => id !== file.id)
                          : [...draft.attachments, file.id].slice(0, 20),
                      })
                    }
                  />
                  <span className="truncate">{file.name}</span>
                </label>
              ))}
            </div>
          ) : null}
        </div>
        {error ? <p className="text-destructive text-sm">{error}</p> : null}
        <div className="flex justify-end">
          <Button disabled={sending} onClick={send}>
            {t("compose.send")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
