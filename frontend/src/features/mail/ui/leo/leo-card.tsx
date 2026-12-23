"use client";

import { useState } from "react";

import { cn } from "cn";
import { ListChecks } from "lucide-react";
import { useTranslations } from "use-intl";

import { LeoOrb } from "@/components/brand/leo-orb";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

import { limitOf, ruleOf, triageOf, urgencyOf } from "../../domain/reading-codes";
import type { MailDetail, MailReading, ReadingDetails } from "../../domain/types";
import { useReading } from "../../model/queries";
import { useLeoMail } from "../../model/use-leo-mail";
import { useMailDates } from "../use-mail-dates";
import { AttentionActions } from "./attention-actions";
import { ReadingDetailsView } from "./reading-details";
import { ThreadAnalysisDialog } from "./thread-analysis-dialog";

const TRIAGE_STYLE: Record<string, string> = {
  needs_you: "border-primary/40 bg-primary/5",
  fyi: "bg-muted/40",
  low: "bg-muted/20",
};

/** Что Leo понял из письма: почему оно здесь, чего ждут, к какому сроку, что будет, если не ответить. */
export function LeoCard({ message }: { message: MailDetail }) {
  const t = useTranslations("mailAssist.leo");
  const reading = useReading(message.id);
  const { readNow } = useLeoMail();
  const [analysing, setAnalysing] = useState(false);

  if (reading.isPending) return <Skeleton className="h-20 w-full rounded-xl" />;
  const data = reading.data;

  return (
    <section
      aria-label={t("cardTitle")}
      className={cn(
        "flex flex-col gap-2 rounded-xl border p-3",
        data?.triage ? TRIAGE_STYLE[data.triage] : "bg-muted/30",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <LeoOrb className="size-4" />
        <span className="font-medium text-sm">{t("cardTitle")}</span>
        {data?.status === "ready" && data.triage ? <Verdict reading={data} /> : null}
        <Button variant="ghost" size="xs" className="ms-auto" onClick={() => setAnalysing(true)}>
          <ListChecks data-icon="inline-start" />
          {t("analyseThread")}
        </Button>
      </div>
      {data?.status === "ready" ? (
        <>
          <ReadingBody reading={data} message={message} />
          <AttentionActions reading={data} />
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-2 text-muted-foreground text-sm">
          <span>{t(data?.status === "pending" ? "reading" : "notRead")}</span>
          <Button size="xs" variant="outline" disabled={readNow.isPending} onClick={() => readNow.mutate(message.id)}>
            {t("readNow")}
          </Button>
        </div>
      )}
      <ThreadAnalysisDialog messageId={analysing ? message.id : null} onClose={() => setAnalysing(false)} />
    </section>
  );
}

function Verdict({ reading }: { reading: MailReading }) {
  const t = useTranslations("mailAssist.leo");
  const { replyBy } = useMailDates();
  const due = reading.reply_by ? replyBy(reading.reply_by) : null;
  return (
    <>
      <Badge variant={reading.triage === "needs_you" ? "default" : "secondary"}>
        {t(`triage.${triageOf(reading.triage)}`)}
      </Badge>
      {reading.urgency && reading.triage === "needs_you" ? (
        <Badge variant="outline">{t(`urgency.${urgencyOf(reading.urgency)}`)}</Badge>
      ) : null}
      {due ? <Badge variant={due.isOverdue ? "destructive" : "outline"}>{due.label}</Badge> : null}
    </>
  );
}

function ReadingBody({ reading, message }: { reading: MailReading; message: MailDetail }) {
  const t = useTranslations("mailAssist.leo");
  const details = reading.details as ReadingDetails;
  const rows = [
    ["why", reading.reason],
    ["action", reading.action],
    ["consequence", reading.consequence],
  ] as const;
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      {reading.source === "rules" ? (
        <p className="text-muted-foreground text-xs">
          {t(`rules.${ruleOf(details.reason_code)}`)} · {t(`limits.${limitOf(reading.error)}`)}
        </p>
      ) : null}
      {reading.summary ? (
        <p dir="auto" className="text-pretty">
          {reading.summary}
        </p>
      ) : null}
      {rows.map(([key, value]) =>
        value ? (
          <p key={key} dir="auto">
            <span className="text-muted-foreground">{t(`labels.${key}`)} </span>
            {value}
          </p>
        ) : null,
      )}
      <ReadingDetailsView details={details} message={message} />
    </div>
  );
}
