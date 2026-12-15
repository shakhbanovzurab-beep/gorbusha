"use client";

import { FileText } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

import type { MailAttachment } from "../../domain/types";
import { useDocumentAnalysis } from "../../model/leo-queries";
import { AnalysisList } from "./analysis-list";
import { LeoError } from "./leo-error";

/** Что сказано в документе из письма и нужен ли он человеку. */
export function DocumentAnalysisDialog({ file, onClose }: { file: MailAttachment | null; onClose: () => void }) {
  const t = useTranslations("mailAssist.analysis");
  const analysis = useDocumentAnalysis(file?.id ?? null);
  const data = analysis.data;

  return (
    <Dialog open={file !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileText className="size-4 text-primary" aria-hidden />
            <span dir="auto" className="truncate">
              {file?.filename}
            </span>
          </DialogTitle>
          <DialogDescription>{t("documentDescription")}</DialogDescription>
        </DialogHeader>
        {analysis.isPending && file ? <Skeleton className="h-32 w-full" /> : null}
        {analysis.isError ? <LeoError error={analysis.error} /> : null}
        {data ? (
          <div className="flex flex-col gap-3 text-sm" aria-live="polite">
            <Badge variant={data.needs_attention ? "default" : "secondary"} className="self-start">
              {data.needs_attention ? t("needsAttention") : t("noAction")}
            </Badge>
            {data.why ? <p dir="auto">{data.why}</p> : null}
            <p dir="auto" className="text-pretty">
              {data.summary}
            </p>
            <AnalysisList
              title={t("keyFacts")}
              items={data.key_facts.map((fact) => `${fact.value} — ${fact.context}`)}
            />
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
