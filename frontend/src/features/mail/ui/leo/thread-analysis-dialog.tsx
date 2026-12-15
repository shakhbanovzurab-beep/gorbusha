"use client";

import { ListChecks } from "lucide-react";
import { useTranslations } from "use-intl";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

import { useThreadAnalysis } from "../../model/leo-queries";
import { AnalysisList } from "./analysis-list";
import { LeoError } from "./leo-error";

/** Разбор всей переписки: итог, договорённости, открытые вопросы, задачи, факты и противоречия. */
export function ThreadAnalysisDialog({ messageId, onClose }: { messageId: string | null; onClose: () => void }) {
  const t = useTranslations("mailAssist.analysis");
  const analysis = useThreadAnalysis(messageId);
  const data = analysis.data;

  return (
    <Dialog open={messageId !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ListChecks className="size-4 text-primary" aria-hidden />
            {t("title")}
          </DialogTitle>
          <DialogDescription>{t("description")}</DialogDescription>
        </DialogHeader>
        {analysis.isPending && messageId ? (
          <div className="flex flex-col gap-2" aria-busy="true">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : null}
        {analysis.isError ? <LeoError error={analysis.error} /> : null}
        {data ? (
          <div className="flex flex-col gap-4 text-sm" aria-live="polite">
            <p dir="auto" className="text-pretty">
              {data.summary}
            </p>
            <AnalysisList title={t("agreements")} items={data.agreements} />
            <AnalysisList title={t("openQuestions")} items={data.open_questions} />
            <AnalysisList
              title={t("tasks")}
              items={data.tasks.map((task) => [task.text, task.owner, task.due].filter(Boolean).join(" · "))}
            />
            <AnalysisList title={t("facts")} items={data.facts.map((fact) => `${fact.value} — ${fact.context}`)} />
            <AnalysisList title={t("conflicts")} items={data.conflicts} tone="warning" />
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
