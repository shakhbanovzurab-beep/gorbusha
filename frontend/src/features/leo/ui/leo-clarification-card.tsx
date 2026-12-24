"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import {
  type ClarificationAnswer,
  isAnswered,
  type LeoClarification,
  NO_ANSWER,
  withChoice,
  withText,
} from "../domain/clarification";
import { ClarificationChoice } from "./leo-clarification-choice";

/** Вопрос Leo к человеку: один или несколько вариантов и свободный ответ; после ответа тот же ход идёт дальше. */
export function LeoClarificationCard({
  clarification,
  onAnswer,
}: {
  readonly clarification: LeoClarification;
  readonly onAnswer?: (clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>;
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
          <p dir="auto" className="mt-1 whitespace-pre-line text-muted-foreground">
            {t("clarification.answered")}:{clarification.answer.includes("\n") ? "\n" : " "}
            {clarification.answer}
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
  onAnswer: ((clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>) | undefined,
  clarification: LeoClarification,
  answer: ClarificationAnswer,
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
  readonly onAnswer?: (clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>;
}) {
  const t = useTranslations("leo");
  const [answer, setAnswer] = useState(NO_ANSWER);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState(false);
  const name = `clarification-${clarification.id}`;
  const ready = isAnswered(answer);
  const chosen = new Set(answer.choices);
  const submit = async () => {
    if (!ready || busy || sent || !onAnswer) return;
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
          {clarification.allow_multiple ? (
            <span className="block font-normal text-muted-foreground text-xs">{t("clarification.several")}</span>
          ) : null}
        </legend>
        <div className="flex flex-col gap-1.5">
          {clarification.options.map((option) => (
            <ClarificationChoice
              key={option}
              option={option}
              name={name}
              multiple={clarification.allow_multiple}
              checked={chosen.has(option)}
              onChoose={() => setAnswer((now) => withChoice(clarification, now, option))}
            />
          ))}
        </div>
        {clarification.allow_free_text ? (
          <Input
            value={answer.text}
            onChange={(event) => {
              const text = event.target.value;
              setAnswer((now) => withText(clarification, now, text));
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
      <div className="mt-3 flex flex-col gap-2">
        {failed ? (
          <span role="alert" className="text-destructive text-xs">
            {t("clarification.failed")}
          </span>
        ) : null}
        <Button className="w-full" disabled={!ready || busy || sent || !onAnswer} onClick={() => void submit()}>
          {busy || sent ? <Spinner data-icon="inline-start" /> : null}
          {sent ? t("clarification.sending") : t("clarification.submit")}
        </Button>
      </div>
    </div>
  );
}
