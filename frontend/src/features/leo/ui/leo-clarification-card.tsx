"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import type { LeoClarification } from "../domain/clarification";

/** Вопрос Leo к человеку: варианты и свободный ответ; после ответа тот же ход идёт дальше. */
export function LeoClarificationCard({
  clarification,
  onAnswer,
}: {
  readonly clarification: LeoClarification;
  readonly onAnswer?: (clarification: LeoClarification, answer: string) => Promise<void>;
}) {
  const t = useTranslations("leo");
  if (clarification.status !== "proposed") {
    return (
      <section
        aria-label={t("clarification.label")}
        className="rounded-2xl border bg-muted/30 px-4 py-3 text-sm leading-relaxed"
      >
        <p dir="auto" className="font-medium">
          {clarification.question}
        </p>
        {clarification.status === "answered" && clarification.answer ? (
          <p dir="auto" className="mt-1 text-muted-foreground">
            {t("clarification.answered")}: {clarification.answer}
          </p>
        ) : (
          <p className="mt-1 text-muted-foreground">{t("clarification.expired")}</p>
        )}
      </section>
    );
  }
  return <OpenClarification clarification={clarification} onAnswer={onAnswer} />;
}

async function sendAnswer(
  onAnswer: ((clarification: LeoClarification, answer: string) => Promise<void>) | undefined,
  clarification: LeoClarification,
  answer: string,
): Promise<boolean> {
  if (!onAnswer) return false;
  try {
    await onAnswer(clarification, answer);
    return true;
  } catch {
    return false;
  }
}

function OpenClarification({
  clarification,
  onAnswer,
}: {
  readonly clarification: LeoClarification;
  readonly onAnswer?: (clarification: LeoClarification, answer: string) => Promise<void>;
}) {
  const t = useTranslations("leo");
  const [selected, setSelected] = useState<string | null>(null);
  const [freeText, setFreeText] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState(false);
  const name = `clarification-${clarification.id}`;
  const answer = freeText.trim() || selected || "";
  const submit = async () => {
    if (!answer || busy || sent || !onAnswer) return;
    setBusy(true);
    setFailed(false);
    const ok = await sendAnswer(onAnswer, clarification, answer);
    if (ok) setSent(true);
    else setFailed(true);
    setBusy(false);
  };
  return (
    <div className="rounded-2xl border bg-card px-4 py-3 text-sm">
      <fieldset className="flex flex-col gap-2" disabled={busy || sent}>
        <legend dir="auto" className="mb-2 font-medium leading-relaxed">
          {clarification.question}
        </legend>
        <div className="flex flex-col gap-1.5">
          {clarification.options.map((option) => (
            <label key={option} className="flex cursor-pointer items-center gap-2">
              <input
                type="radio"
                name={name}
                value={option}
                checked={selected === option}
                onChange={() => {
                  setSelected(option);
                  setFreeText("");
                }}
                className="accent-primary"
              />
              <span dir="auto">{option}</span>
            </label>
          ))}
        </div>
        {clarification.allow_free_text ? (
          <Input
            value={freeText}
            onChange={(event) => {
              setFreeText(event.target.value);
              setSelected(null);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                event.preventDefault();
                void submit();
              }
            }}
            placeholder={t("clarification.placeholder")}
            aria-label={t("clarification.answer")}
            dir="auto"
          />
        ) : null}
      </fieldset>
      <div className="mt-3 flex items-center justify-between gap-2">
        {failed ? (
          <span role="alert" className="text-destructive text-xs">
            {t("clarification.failed")}
          </span>
        ) : (
          <span className="text-muted-foreground text-xs">{sent ? t("clarification.sending") : ""}</span>
        )}
        <Button size="sm" disabled={!answer || busy || sent || !onAnswer} onClick={() => void submit()}>
          {busy || sent ? <Spinner data-icon="inline-start" /> : null}
          {t("clarification.submit")}
        </Button>
      </div>
    </div>
  );
}
