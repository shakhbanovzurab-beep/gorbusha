"use client";

import { cn } from "cn";
import { HardDrive } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Progress } from "@/components/ui/progress";
import { formatBytes } from "@/i18n/format-units";
import { Link } from "@/lib/navigation";

import type { StorageStanding } from "../domain/contract";
import { useStorage } from "../model/storage-resource";

/**
 * How much of the plan's storage the files take. Over the limit (FL-D2) everything stays and only new uploads
 * wait; the notice names the date the newest files over the limit go, and how to avoid it.
 */
export function StorageMeter() {
  const storage = useStorage();
  if (storage.status !== "ready") return null;
  return (
    <div className="flex flex-col gap-3">
      <StorageBar standing={storage.data} />
      {storage.data.removal_at ? <OverLimitNotice date={storage.data.removal_at} /> : null}
    </div>
  );
}

function StorageBar({ standing }: { standing: StorageStanding }) {
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const used = formatBytes(locale, standing.used_bytes);
  const limit = standing.limit_bytes;
  if (limit === null || limit === 0) return null;
  const over = standing.used_bytes > limit;
  const percent = Math.min(100, (standing.used_bytes / limit) * 100);
  return (
    <section aria-label={t("storage.label")} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
      <span className="flex items-center gap-1.5 font-medium text-foreground">
        <HardDrive className="size-3.5 text-muted-foreground" aria-hidden="true" />
        {t("storage.title")}
      </span>
      <span className="text-muted-foreground tabular-nums">
        {t("storage.ratio", { used, limit: formatBytes(locale, limit) })}
      </span>
      <Progress
        value={percent}
        aria-label={t("storage.ratio", { used, limit: formatBytes(locale, limit) })}
        className={cn("h-1.5 w-28", over && "*:data-[slot=progress-indicator]:bg-destructive")}
      />
      <span className="text-muted-foreground tabular-nums">{Math.round(percent)}%</span>
    </section>
  );
}

function OverLimitNotice({ date }: { date: string }) {
  const t = useTranslations("fileManager");
  const format = useFormatter();
  return (
    <Alert variant="destructive" role="status">
      <HardDrive aria-hidden="true" />
      <AlertTitle>{t("storage.overTitle")}</AlertTitle>
      <AlertDescription>
        <p>{t("storage.overDescription", { date: format.dateTime(new Date(date), { dateStyle: "long" }) })}</p>
        <p>
          <Link href="/app/upgrade">{t("storage.upgrade")}</Link>
        </p>
      </AlertDescription>
    </Alert>
  );
}
