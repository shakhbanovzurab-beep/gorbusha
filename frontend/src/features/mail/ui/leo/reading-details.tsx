"use client";

import { ClipboardPlus } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import { factOf } from "../../domain/reading-codes";
import type { MailDetail, ReadingDetails, Task } from "../../domain/types";
import { useLeoMail } from "../../model/use-leo-mail";

/** Задачи, факты, вопросы и обещания из письма; задачу можно сразу поставить в «Задачи». */
export function ReadingDetailsView({ details, message }: { details: ReadingDetails; message: MailDetail }) {
  const t = useTranslations("mailAssist.leo");
  const { createTask } = useLeoMail();
  const tasks = details.tasks ?? [];
  const facts = details.facts ?? [];
  const questions = details.questions ?? [];
  const promises: { key: "myCommitments" | "theirCommitments"; items: Task[] }[] = [
    { key: "myCommitments", items: details.my_commitments ?? [] },
    { key: "theirCommitments", items: details.their_commitments ?? [] },
  ];

  return (
    <div className="flex flex-col gap-2">
      {tasks.length > 0 ? (
        <ul className="flex flex-col gap-1">
          {tasks.map((task) => (
            <li key={task.text} className="flex items-center gap-2">
              <span dir="auto" className="flex-1">
                • {task.text}
                {task.due ? <span className="text-muted-foreground"> — {task.due}</span> : null}
              </span>
              <Button size="xs" variant="ghost" onClick={() => void createTask({ task, message })}>
                <ClipboardPlus data-icon="inline-start" />
                {t("toTask")}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {facts.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {facts.map((fact) => (
            <Badge key={`${fact.kind}:${fact.value}`} variant="outline" title={fact.context} className="font-normal">
              <span className="text-muted-foreground">{t(`facts.${factOf(fact.kind)}`)}:</span> {fact.value}
            </Badge>
          ))}
        </div>
      ) : null}
      {questions.length > 0 ? (
        <div>
          <span className="text-muted-foreground">{t("labels.questions")}</span>
          <ul className="list-disc ps-5">
            {questions.map((question) => (
              <li key={question} dir="auto">
                {question}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {promises.map(({ key, items }) =>
        items.length > 0 ? (
          <div key={key}>
            <span className="text-muted-foreground">{t(`labels.${key}`)}</span>
            <ul className="list-disc ps-5">
              {items.map((item) => (
                <li key={item.text} dir="auto">
                  {item.text}
                  {item.due ? <span className="text-muted-foreground"> — {item.due}</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
    </div>
  );
}
