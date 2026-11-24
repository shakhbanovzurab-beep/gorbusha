"use client";

import { PenLine, Sparkles } from "lucide-react";
import { ThinkingOrb } from "thinking-orbs";
import { useFormatter, useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import type { MailInsight } from "../domain/contract";

/** Leo's reading of the open email: what it says, what to do next and a reply to start. */
export function LeoMailInsight({ insight, onDraft }: { insight: MailInsight; onDraft: (text: string) => void }) {
  const t = useTranslations("mailLeo");
  const format = useFormatter();
  return (
    <section className="flex flex-col gap-2 rounded-xl border bg-muted/20 p-3" aria-label={t("card.label")}>
      <div className="flex items-center gap-2">
        <ThinkingOrb state="breathing" size={20} aria-hidden="true" />
        <span className="font-medium">Leo</span>
        {insight.waiting ? (
          <Badge variant="secondary" className="ms-auto">
            {t("tags.needsYou")}
          </Badge>
        ) : null}
      </div>
      {insight.next_step ? (
        <p className="flex items-center gap-1.5 font-medium text-sm">
          <Sparkles className="size-3.5" aria-hidden="true" />
          {insight.next_step}
        </p>
      ) : null}
      <p className="text-muted-foreground text-sm">{insight.summary}</p>
      {insight.key_points.length > 1 ? (
        <ul className="list-inside list-disc text-muted-foreground text-xs">
          {insight.key_points.slice(1, 4).map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        {insight.labels.map((label) => (
          <Badge key={label} variant="outline">
            {label}
          </Badge>
        ))}
        {insight.reply_by ? (
          <span className="text-muted-foreground text-xs">
            {format.dateTime(new Date(insight.reply_by), { dateStyle: "short" })}
          </span>
        ) : null}
        {insight.draft ? (
          <Button size="sm" variant="outline" className="ms-auto" onClick={() => onDraft(insight.draft as string)}>
            <PenLine data-icon="inline-start" />
            {t("card.reviewDraft")}
          </Button>
        ) : null}
      </div>
    </section>
  );
}
