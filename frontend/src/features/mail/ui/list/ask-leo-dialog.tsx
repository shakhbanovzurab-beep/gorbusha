"use client";

import { useState } from "react";

import { Sparkles } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";

import { useAskLeo } from "../../model/leo-queries";
import { mailRoute } from "../../model/mail-route";
import { LeoError } from "../leo/leo-error";

/** Вопрос Leo по всей почте: «Что мне обещал отправить Иван?» — ответ и письма, на которых он основан. */
export function AskLeoDialog({
  open,
  onOpenChange,
  initial,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initial: string;
}) {
  const t = useTranslations("mail.ask");
  const [question, setQuestion] = useState<string | null>(null);
  const ask = useAskLeo(question);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="size-4 text-primary" aria-hidden />
            {t("title")}
          </DialogTitle>
          <DialogDescription>{t("description")}</DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-3"
          action={(data) => {
            const asked = String(data.get("question") ?? "").trim();
            if (asked.length >= 2) setQuestion(asked);
          }}
        >
          <Textarea
            name="question"
            defaultValue={initial}
            placeholder={t("placeholder")}
            dir="auto"
            rows={3}
            required
          />
          <div className="flex justify-end">
            <Button type="submit" disabled={ask.isFetching}>
              {ask.isFetching ? <Spinner data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
              {t("submit")}
            </Button>
          </div>
        </form>
        {ask.isError ? <LeoError error={ask.error} /> : null}
        {ask.data ? (
          <div className="flex flex-col gap-3 rounded-lg border bg-muted/40 p-3" aria-live="polite">
            <p dir="auto" className="whitespace-pre-wrap text-sm">
              {ask.data.answer || t("nothing")}
            </p>
            {ask.data.sources.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {ask.data.sources.map((id, index) => (
                  <Button
                    key={id}
                    size="xs"
                    variant="outline"
                    onClick={() => {
                      mailRoute.go({ kind: "view", view: "inbox" });
                      mailRoute.open(id);
                      onOpenChange(false);
                    }}
                  >
                    {t("source", { number: String(index + 1) })}
                  </Button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
