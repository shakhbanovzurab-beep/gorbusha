"use client";

import { useEffect, useState } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { useSendMail } from "../model/account-mail";

type Draft = { to: string; cc: string; subject: string; text: string };

const emptyDraft: Draft = { to: "", cc: "", subject: "", text: "" };

const addresses = (value: string) =>
  value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

/** New mail from the account's SMTP; the dialog keeps the draft open when sending fails. */
export function ComposeMail({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations("mail");
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const sendMail = useSendMail();

  useEffect(() => {
    if (open) setDraft(emptyDraft);
  }, [open]);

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
      });
      toast.success(t("compose.sent"));
      onOpenChange(false);
    } catch {
      toast.error(t("toasts.sendFailed"));
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col gap-3 sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("compose.title")}</DialogTitle>
        </DialogHeader>
        <Input
          autoFocus
          value={draft.to}
          onChange={(event) => setDraft({ ...draft, to: event.target.value })}
          placeholder={t("compose.to")}
          aria-label={t("compose.to")}
        />
        <Input
          value={draft.cc}
          onChange={(event) => setDraft({ ...draft, cc: event.target.value })}
          placeholder={t("compose.cc")}
          aria-label={t("compose.cc")}
        />
        <Input
          value={draft.subject}
          onChange={(event) => setDraft({ ...draft, subject: event.target.value })}
          placeholder={t("compose.subject")}
          aria-label={t("compose.subject")}
        />
        <Textarea
          value={draft.text}
          onChange={(event) => setDraft({ ...draft, text: event.target.value })}
          placeholder={t("compose.body")}
          aria-label={t("compose.body")}
          className="min-h-64 resize-y"
        />
        <div className="flex justify-end">
          <Button disabled={sendMail.isPending} onClick={() => void submit()}>
            {t("compose.send")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
